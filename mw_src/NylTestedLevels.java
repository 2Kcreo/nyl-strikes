package com.creo.studies;

import java.awt.BasicStroke;
import java.awt.Color;
import java.awt.Font;
import java.awt.FontMetrics;
import java.awt.Graphics2D;
import java.awt.Polygon;
import java.awt.Rectangle;
import java.awt.RenderingHints;
import java.awt.Stroke;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.time.Instant;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.ZoneId;
import java.time.ZonedDateTime;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.TreeMap;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;

import com.motivewave.platform.sdk.common.BarSize;
import com.motivewave.platform.sdk.common.DataContext;
import com.motivewave.platform.sdk.common.DataSeries;
import com.motivewave.platform.sdk.common.Defaults;
import com.motivewave.platform.sdk.common.DrawContext;
import com.motivewave.platform.sdk.common.Instrument;
import com.motivewave.platform.sdk.common.Settings;
import com.motivewave.platform.sdk.common.desc.BooleanDescriptor;
import com.motivewave.platform.sdk.common.desc.ColorDescriptor;
import com.motivewave.platform.sdk.common.desc.DoubleDescriptor;
import com.motivewave.platform.sdk.common.desc.FontDescriptor;
import com.motivewave.platform.sdk.common.desc.IntegerDescriptor;
import com.motivewave.platform.sdk.common.desc.SettingGroup;
import com.motivewave.platform.sdk.common.desc.SettingTab;
import com.motivewave.platform.sdk.common.desc.SettingsDescriptor;
import com.motivewave.platform.sdk.draw.Figure;
import com.motivewave.platform.sdk.study.Study;
import com.motivewave.platform.sdk.study.StudyHeader;

/**
 * NYL Tested Levels: only the level types that came out better than the same levels moved, every time they were tested.
 *   1. 10-day LVNs: thin spots in the last 10 full sessions' volume profile (max 2). Tested as: price touches and bounces.
 *   2. Prior day high / low (9:30-4:00). Tested as a RECLAIM: price closes through it, then closes back within 10 minutes.
 * Levels are set at 6 pm ET from finished sessions and never move. Built from 1-minute bars and shared, so every chart shows the same.
 * The score runs the same exam on whatever 1-minute history is loaded: the real levels against 20 moved copies. More history = a better answer.
 */
@StudyHeader(
    namespace = "com.creo",
    id = "NYL_TESTED",
    name = "NYL Tested Levels",
    label = "Tested Levels",
    desc = "10-day volume thin spots and prior day high / low, with a live test against moved lines",
    menu = "Creo",
    overlay = true,
    studyOverlay = true,
    signals = false,
    requiresBarUpdates = true)
public class NylTestedLevels extends Study
{
  static final String S_LVN = "sLvn", S_PD = "sPd", HALF = "half", MARKS = "marks", SCORE = "score", DAYS = "testDays", FILL = "fill", LABELS = "labels", FONT = "font", C_LVN = "cLvn", C_PD = "cPd", C_UP = "cUp", C_DN = "cDn";
  static final Color D_LVN = new Color(86, 178, 208), D_PD = new Color(95, 99, 115), D_UP = new Color(22, 130, 80), D_DN = new Color(200, 50, 50);
  static final ZoneId ET = ZoneId.of("America/New_York");
  static final int N = 1380, R0 = 930, R1 = 1320;                       // minutes after 6 pm: 9:30 = 930, 4 pm = 1320
  static final int[][] SESS = {{0, 480}, {480, 840}, {840, 930}, {930, 1080}, {1080, 1320}};
  /** the moved copies, in points (same 20 as in the research test) */
  static final double[] MOVE = {-51.2251, 51.3573, -38.1897, 27.8611, -17.4269, -32.2516, 33.3813, -17.0374, -17.1941, 59.9629, -44.3566, 25.553, -34.5726, 58.8384, 55.3955, 52.9904, -32.6582, 37.186, 45.451, -17.7361};

  static final class Day { LocalDate d; double[] h = new double[N], l = new double[N], c = new double[N], v = new double[N]; int bars, rth; double rh = -1e18, rl = 1e18; }
  static final class Mark { long time; double price, stop; boolean up; }
  static final class Levels { LocalDate day; double[] lvn = new double[0]; double pdh = Double.NaN, pdl = Double.NaN; boolean exact; }
  static final class Score { int days, lvnN, recN; double lvn, lvnMoved, rec, recMoved; LocalDate first, last; }
  static final class Result { Levels lv; Score score; List<Mark> marks = new ArrayList<>(); String note = ""; }

  static final Map<String, Result> SHARED = new ConcurrentHashMap<>();    // symbol|session -> result from 1-minute bars
  static final ExecutorService WORK = Executors.newSingleThreadExecutor(r -> { Thread t = new Thread(r, "nyl-tested"); t.setDaemon(true); t.setPriority(Thread.MIN_PRIORITY); return t; });
  private final AtomicBoolean busy = new AtomicBoolean();
  private volatile Result res = new Result();
  private volatile String lastError = "", histKey = "";
  private volatile TreeMap<LocalDate, Day> hist = new TreeMap<>();
  private volatile Score histScore;
  private long checkedAt = 0, lastStart = -1; private int lastSize = -1;

  @Override
  public void initialize(Defaults defaults)
  {
    SettingsDescriptor sd = new SettingsDescriptor();
    setSettingsDescriptor(sd);
    SettingTab tab = sd.addTab("Levels");
    SettingGroup g = tab.addGroup("Levels (set at 6 pm ET, they don't move)");
    g.addRow(new BooleanDescriptor(S_LVN, "10-day thin spots (LVN)", true), new BooleanDescriptor(S_PD, "Prior day high / low", true));
    g.addRow(new DoubleDescriptor(HALF, "Zone size +/- points", 2.5, 0.25, 50, 0.25));
    g.addRow(new BooleanDescriptor(MARKS, "Mark reclaims of the prior day high / low", true));
    g = tab.addGroup("Test against moved lines");
    g.addRow(new BooleanDescriptor(SCORE, "Show the score", true), new IntegerDescriptor(DAYS, "Use at most this many days", 500, 20, 2000, 10));
    tab = sd.addTab("Look");
    g = tab.addGroup("Look");
    g.addRow(new ColorDescriptor(C_LVN, "10-day LVN", D_LVN), new ColorDescriptor(C_PD, "Prior day high / low", D_PD));
    g.addRow(new ColorDescriptor(C_UP, "Reclaim up", D_UP), new ColorDescriptor(C_DN, "Reclaim down", D_DN));
    g.addRow(new IntegerDescriptor(FILL, "Fill strength %", 26, 0, 100, 1), new BooleanDescriptor(LABELS, "Labels", true));
    g.addRow(new FontDescriptor(FONT, "Font", new Font("SansSerif", Font.PLAIN, 11)));
    setRuntimeDescriptor(createRD());
  }

  @Override
  public List<BarSize> getBarSizes()
  {
    List<BarSize> list = new ArrayList<>();
    List<BarSize> base = super.getBarSizes();
    if (base != null) list.addAll(base);
    try { BarSize m1 = BarSize.getBarSize(1); if (m1 != null && !list.contains(m1)) list.add(m1); } catch (Throwable ignore) { }
    return list;
  }

  @Override
  protected void calculateValues(DataContext ctx)
  {
    clearFigures();
    addFigure(new Fig());
    lastSize = -1;
    update(ctx);
  }
  @Override
  protected void calculate(int index, DataContext ctx) { }
  @Override
  public void onBarUpdate(DataContext ctx)
  {
    long now = System.currentTimeMillis();
    if (now - checkedAt > 3_000L) { checkedAt = now; update(ctx); }
    super.onBarUpdate(ctx);
  }

  // =====================================================================================================
  //  Data: copy the bars on MotiveWave's thread, do the work on ours
  // =====================================================================================================
  static boolean oneMinute(DataContext ctx)
  { try { BarSize b = ctx.getChartBarSize(); return b != null && b.isLinear() && b.getIntervalMinutes() == 1; } catch (Throwable t) { return false; } }
  static LocalDate session(long t)
  { ZonedDateTime z = Instant.ofEpochMilli(t).atZone(ET); LocalDate d = z.toLocalTime().isBefore(LocalTime.of(18, 0)) ? z.toLocalDate() : z.toLocalDate().plusDays(1); while (d.getDayOfWeek().getValue() > 5) d = d.plusDays(1); return d; }
  static long sessionStart(LocalDate d) { return ZonedDateTime.of(d.minusDays(1), LocalTime.of(18, 0), ET).toInstant().toEpochMilli(); }
  static String clean(DataContext ctx) { Instrument i = ctx.getInstrument(); String s = i == null || i.getSymbol() == null ? "" : i.getSymbol(); return s.toUpperCase(Locale.US).replaceAll("[^A-Z0-9]", ""); }

  private void update(DataContext ctx)
  {
    try {
      String sym = clean(ctx); DataSeries chart = ctx.getDataSeries(), ds = chart; boolean real1m = oneMinute(ctx);
      if (!real1m) try { DataSeries m = ctx.getDataSeries(BarSize.getBarSize(1)); if (m != null && m.size() > 0) { ds = m; real1m = true; } } catch (Throwable ignore) { }
      if (ds == null || ds.size() < 2) return;
      long end = ds.getStartTime(ds.size() - 1); LocalDate cur = session(chart != null && chart.size() > 0 ? chart.getStartTime(chart.size() - 1) : end);
      if (!real1m) {                                                     // no 1-minute bars on this chart: use what a 1-minute chart worked out, or the file it left
        Result r = SHARED.get(sym + "|" + cur);
        if (r == null) { Levels lv = readLevels(sym, cur); if (lv != null) { r = new Result(); r.lv = lv; } else { r = new Result(); r.note = "Open a 1-minute chart of this market once today (30+ days loaded). This chart then shows the same levels."; } }
        res = r; return;
      }
      if (ds.size() == lastSize && end == lastStart || !busy.compareAndSet(false, true)) return;
      lastSize = ds.size(); lastStart = end;
      int n = ds.size(), from = n; long t0 = sessionStart(cur); while (from > 0 && ds.getStartTime(from - 1) >= t0) from--;
      int max = getSettings().getInteger(DAYS, 500) + 14; long oldest = t0 - max * 7L / 5 * 86_400_000L; int lo = 0; while (lo < from && ds.getStartTime(lo) < oldest) lo++;
      String key = sym + "|" + cur + "|" + from + "|" + ds.getStartTime(lo); boolean redo = !key.equals(histKey);
      int a = redo ? lo : from; long[] t = new long[n - a]; double[][] b = new double[4][n - a];
      for (int i = a; i < n; i++) { t[i - a] = ds.getStartTime(i); b[0][i - a] = ds.getHigh(i); b[1][i - a] = ds.getLow(i); b[2][i - a] = ds.getClose(i); b[3][i - a] = ds.getVolume(i); }
      Runnable job = () -> {
        try {
          if (redo) { TreeMap<LocalDate, Day> h = days(t, b, d -> d.isBefore(cur)); hist = h; histScore = null; }
          Day today = days(t, b, d -> d.equals(cur)).get(cur);
          Result r = new Result(); r.lv = levels(sym, hist, cur); r.score = histScore;
          if (today != null) marks(r, today, unit(sym, hist, cur));
          if (r.lv.lvn.length == 0 && !r.lv.exact) r.note = "Needs 10 full days of 1-minute bars for the thin spots (" + usable(hist).size() + " loaded)";
          publish(sym, cur, r);
          if (redo) { histScore = score(sym, hist); Result q = new Result(); q.lv = r.lv; q.marks = r.marks; q.note = r.note; q.score = histScore; publish(sym, cur, q); writeScore(sym, histScore); histKey = key; }
          lastError = "";
        }
        catch (Throwable e) { lastError = String.valueOf(e); }
        finally { busy.set(false); }
      };
      WORK.submit(job);
    }
    catch (Throwable e) { lastError = String.valueOf(e); busy.set(false); }
  }
  private void publish(String sym, LocalDate cur, Result r) { res = r; SHARED.put(sym + "|" + cur, r); if (r.lv.exact) writeLevels(sym, r.lv); }

  static TreeMap<LocalDate, Day> days(long[] t, double[][] b, java.util.function.Predicate<LocalDate> keep)
  {
    TreeMap<LocalDate, Day> out = new TreeMap<>(); LocalDate d = null; long s0 = 0, s1 = 0; Day x = null; boolean[] ok = null;
    for (int i = 0; i <= t.length; i++) {
      if (i == t.length || t[i] < s0 || t[i] >= s1) {
        if (x != null && x.bars > 0) fill(x, ok);
        if (i == t.length) break;
        d = session(t[i]); s0 = sessionStart(d); s1 = s0 + N * 60_000L; x = null;
        if (t[i] < s0 || t[i] >= s1) { s1 = s0; continue; }                // the 5-6 pm break or a weekend print
        if (keep.test(d)) { x = out.computeIfAbsent(d, k -> new Day()); x.d = d; ok = new boolean[N]; }
      }
      if (x == null) continue;
      int m = (int) ((t[i] - s0) / 60_000L); if (m < 0 || m >= N) continue;
      if (!ok[m]) { x.bars++; if (m >= R0 && m < R1) x.rth++; }
      x.h[m] = ok[m] ? Math.max(x.h[m], b[0][i]) : b[0][i]; x.l[m] = ok[m] ? Math.min(x.l[m], b[1][i]) : b[1][i]; x.c[m] = b[2][i]; x.v[m] += b[3][i]; ok[m] = true;
      if (m >= R0 && m < R1) { x.rh = Math.max(x.rh, b[0][i]); x.rl = Math.min(x.rl, b[1][i]); }
    }
    return out;
  }
  static void fill(Day x, boolean[] ok)
  { int f = 0; while (f < N && !ok[f]) f++; if (f == N) return; double last = x.c[f]; for (int i = 0; i < N; i++) if (ok[i]) last = x.c[i]; else x.h[i] = x.l[i] = x.c[i] = last; }

  /** full sessions: a real overnight and at least 330 of the 390 day minutes */
  static List<Day> usable(TreeMap<LocalDate, Day> h) { List<Day> o = new ArrayList<>(); for (Day d : h.values()) if (d.rth >= 330 && d.bars - d.rth >= 300) o.add(d); return o; }
  static double unit(String sym, List<Day> last10)
  { if (sym.contains("NQ") || last10.isEmpty()) return 1; double s = 0; for (Day d : last10) s += d.rh - d.rl; return s / last10.size() / 330; }
  static double unit(String sym, TreeMap<LocalDate, Day> h, LocalDate cur) { List<Day> u = usable(h); return unit(sym, u.subList(Math.max(0, u.size() - 10), u.size())); }

  static Levels levels(String sym, TreeMap<LocalDate, Day> h, LocalDate cur)
  {
    Levels saved = readLevels(sym, cur); if (saved != null) return saved;  // set once per session, then fixed
    Levels lv = new Levels(); lv.day = cur; List<Day> u = usable(h);
    Day p = null; for (Day d : h.values()) if (d.rth >= 100) p = d;         // half days count for the high / low
    if (p != null) { lv.pdh = p.rh; lv.pdl = p.rl; }
    if (u.size() >= 10) { List<Day> l10 = u.subList(u.size() - 10, u.size()); lv.lvn = lvns(l10, 2 * unit(sym, l10)); lv.exact = p != null; }
    return lv;
  }

  // =====================================================================================================
  //  10-day profile and its thin spots (same rules as the research: smoothing 2, window 6, thin = under 30% of the peak, heavy = over 40%)
  // =====================================================================================================
  static double[] lvns(List<Day> P, double bin)
  {
    int lo = Integer.MAX_VALUE, hi = Integer.MIN_VALUE;
    for (Day x : P) for (int i = 0; i < N; i++) { lo = Math.min(lo, (int) Math.floor(x.l[i] / bin)); hi = Math.max(hi, (int) Math.floor(x.h[i] / bin)); }
    int n = hi - lo + 1; if (n < 14 || n > 200_000) return new double[0];
    double[] raw = new double[n], sm = new double[n], pre = new double[n], suf = new double[n];
    for (Day x : P) for (int i = 0; i < N; i++) { if (x.v[i] <= 0) continue; int a = (int) Math.floor(x.l[i] / bin) - lo, b = (int) Math.floor(x.h[i] / bin) - lo; double s = x.v[i] / (b - a + 1); for (int k = a; k <= b; k++) raw[k] += s; }
    double peak = 0;
    for (int i = 0; i < n; i++) { int a = Math.max(0, i - 2), b = Math.min(n, i + 3); double s = 0; for (int k = a; k < b; k++) s += raw[k]; sm[i] = s / (b - a); peak = Math.max(peak, sm[i]); }
    for (int i = 0; i < n; i++) pre[i] = i == 0 ? sm[0] : Math.max(pre[i - 1], sm[i]);
    for (int i = n - 1; i >= 0; i--) suf[i] = i == n - 1 ? sm[i] : Math.max(suf[i + 1], sm[i]);
    List<Integer> I = new ArrayList<>();
    for (int i = 6; i + 6 <= n - 1; i++) {
      if (sm[i] > peak * .3 || pre[i] < peak * .4 || suf[i] < peak * .4) continue;
      boolean ok = true; for (int k = i - 6; k <= i + 6 && ok; k++) if (k != i && (sm[k] < sm[i] || k < i && sm[k] == sm[i])) ok = false;
      if (ok) I.add(i);
    }
    I.sort((a, b) -> Double.compare(sm[a], sm[b]));
    double[] out = new double[Math.min(2, I.size())]; for (int i = 0; i < out.length; i++) out[i] = (lo + I.get(i)) * bin + bin / 2;
    return out;
  }

  // =====================================================================================================
  //  The two tests
  // =====================================================================================================
  /** 1 = bounced 15 points back out before a close 10 points through, 0 = didn't, -1 = never touched */
  static int bounce(Day x, double p, int a, int z, double half, double go, double thru)
  {
    for (int i = Math.max(a, 1); i < z; i++) {
      if (x.l[i] > p + half || x.h[i] < p - half) continue;
      int side = x.c[i - 1] > p + half ? 1 : x.c[i - 1] < p - half ? -1 : 0; if (side == 0) continue;
      for (int j = i; j < Math.min(i + 60, N); j++) {
        if (side == 1 ? x.c[j] < p - half - thru : x.c[j] > p + half + thru) return 0;
        if (side == 1 ? x.h[j] >= p + half + go : x.l[j] <= p - half - go) return 1;
      }
      return 0;
    }
    return -1;
  }
  /** first reclaim in the window: {minute, side, stop}, or null */
  static double[] reclaim(Day x, double p, int a, int z, double half, double tick)
  {
    for (int i = Math.max(a, 1); i < z; i++) {
      if (x.l[i] > p + half || x.h[i] < p - half) continue;
      int side = x.c[i - 1] > p + half ? 1 : x.c[i - 1] < p - half ? -1 : 0; if (side == 0) continue;
      double ext = side == 1 ? x.l[i] : x.h[i]; boolean broke = false;
      for (int q = i; q < Math.min(i + 10, N); q++) {
        ext = side == 1 ? Math.min(ext, x.l[q]) : Math.max(ext, x.h[q]);
        if (side == 1 ? x.c[q] < p - half : x.c[q] > p + half) broke = true;
        if (broke && (side == 1 ? x.c[q] > p + half + tick : x.c[q] < p - half - tick)) return new double[] {q, side, ext - side * 4 * tick};
      }
    }
    return null;
  }
  /** result in R: stop past the extreme, target 2R, out after 30 minutes, no costs */
  static double play(Day x, double[] e, double rmin, double rmax)
  {
    int q = (int) e[0], side = (int) e[1]; double in = x.c[q], risk = (in - e[2]) * side; if (risk < rmin || risk > rmax) return Double.NaN;
    int k = q;
    for (k = q + 1; k < Math.min(q + 31, N); k++) { if (side == 1 ? x.l[k] <= in - risk : x.h[k] >= in + risk) return -1; if (side == 1 ? x.h[k] > in + 2 * risk : x.l[k] < in - 2 * risk) return 2; }
    return (x.c[k - 1] - in) * side / risk;
  }
  static Score score(String sym, TreeMap<LocalDate, Day> h)
  {
    List<Day> u = usable(h); Score s = new Score(); double lm = 0, rm = 0; long lmN = 0, rmN = 0;
    for (int n = 10; n < u.size(); n++) {
      List<Day> P = u.subList(n - 10, n); Day x = u.get(n), y = P.get(9); if (P.get(0).d.plusDays(21).isBefore(x.d)) continue;
      double f = unit(sym, P); double[] lv = lvns(P, 2 * f); s.days++; if (s.first == null) s.first = x.d; s.last = x.d;
      for (int k = 0; k <= MOVE.length; k++) {
        double o = k == 0 ? 0 : MOVE[k - 1] * f;
        for (int[] w : SESS) {
          for (double p : lv) { int r = bounce(x, p + o, w[0], w[1], 2.5 * f, 15 * f, 10 * f); if (r >= 0) if (k == 0) { s.lvnN++; s.lvn += r; } else { lmN++; lm += r; } }
          for (double p : new double[] {y.rh, y.rl}) { double[] e = reclaim(x, p + o, w[0], w[1], 2.5 * f, .25 * f); if (e == null) continue; double r = play(x, e, 2 * f, 25 * f); if (Double.isNaN(r)) continue; if (k == 0) { s.recN++; s.rec += r; } else { rmN++; rm += r; } }
        }
      }
    }
    s.lvn /= Math.max(1, s.lvnN); s.rec /= Math.max(1, s.recN); s.lvnMoved = lm / Math.max(1, lmN); s.recMoved = rm / Math.max(1, rmN);
    return s;
  }
  static void marks(Result r, Day x, double f)
  {
    int last = N; while (last > 1 && x.v[last - 1] <= 0) last--;
    for (double p : new double[] {r.lv.pdh, r.lv.pdl}) for (int[] w : SESS) {
      if (Double.isNaN(p) || w[0] >= last) continue;
      double[] e = reclaim(x, p, w[0], Math.min(w[1], last), 2.5 * f, .25 * f); if (e == null || e[0] >= last - 1) continue;   // only once that minute has closed
      Mark m = new Mark(); m.time = sessionStart(r.lv.day) + (long) e[0] * 60_000L; m.up = e[1] > 0; m.stop = e[2]; m.price = m.up ? x.l[(int) e[0]] : x.h[(int) e[0]]; r.marks.add(m);
    }
  }

  // =====================================================================================================
  //  Files: today's levels (so every chart and every restart shows the same) and the score
  // =====================================================================================================
  static File folder() { return new File(System.getProperty("user.home"), "MotiveWave Extensions/nyl_tested"); }
  static void write(String name, String txt)
  { try { folder().mkdirs(); File tmp = new File(folder(), name + ".tmp"); Files.write(tmp.toPath(), txt.getBytes(StandardCharsets.UTF_8)); Files.move(tmp.toPath(), new File(folder(), name).toPath(), StandardCopyOption.REPLACE_EXISTING); } catch (Exception ignore) { } }
  static void writeLevels(String sym, Levels v)
  {
    File f = new File(folder(), "levels_" + sym + "_" + v.day + ".txt"); if (f.isFile()) return;
    StringBuilder b = new StringBuilder("pdh " + v.pdh + "\npdl " + v.pdl + "\n"); for (double x : v.lvn) b.append("lvn ").append(x).append('\n'); write(f.getName(), b.toString());
  }
  static Levels readLevels(String sym, LocalDate day)
  {
    try {
      File f = new File(folder(), "levels_" + sym + "_" + day + ".txt"); if (!f.isFile()) return null;
      Levels v = new Levels(); v.day = day; v.exact = true; List<Double> l = new ArrayList<>();
      for (String s : Files.readAllLines(f.toPath(), StandardCharsets.UTF_8)) { String[] p = s.trim().split(" "); if (p.length < 2) continue; double x = Double.parseDouble(p[1]); if (p[0].equals("pdh")) v.pdh = x; else if (p[0].equals("pdl")) v.pdl = x; else l.add(x); }
      v.lvn = l.stream().mapToDouble(Double::doubleValue).toArray(); return Double.isNaN(v.pdh) ? null : v;
    }
    catch (Exception e) { return null; }
  }
  static void writeScore(String sym, Score s)
  {
    if (s.days == 0) return;
    write("score_" + sym + ".txt", String.format(Locale.US, "market %s%ndays %d  (%s to %s)%nLVN bounce: %d touches, %.1f%%  | moved lines %.1f%%%nPrior day high/low reclaim: %d trades, %+.3fR  | moved lines %+.3fR%n", sym, s.days, s.first, s.last, s.lvnN, 100 * s.lvn, 100 * s.lvnMoved, s.recN, s.rec, s.recMoved));
  }

  // =====================================================================================================
  //  Drawing
  // =====================================================================================================
  static Color alpha(Color c, int pct) { return new Color(c.getRed(), c.getGreen(), c.getBlue(), Math.max(0, Math.min(255, pct * 255 / 100))); }
  static double lum(Color c) { return (0.299 * c.getRed() + 0.587 * c.getGreen() + 0.114 * c.getBlue()) / 255; }
  static Color mix(Color a, Color b, double t) { return new Color((int) (a.getRed() * (1 - t) + b.getRed() * t), (int) (a.getGreen() * (1 - t) + b.getGreen() * t), (int) (a.getBlue() * (1 - t) + b.getBlue() * t)); }
  static Color pick(Settings s, String id, Color def, Color bg) { Color c = s.getColor(id) == null ? def : s.getColor(id); return bg != null && lum(bg) < 0.4 && lum(c) < 0.45 ? mix(c, Color.WHITE, 0.5) : c; }

  class Fig extends Figure
  {
    @Override public boolean isVisible(DrawContext dc) { return true; }
    @Override public boolean contains(double x, double y, DrawContext dc) { return false; }
    @Override public void draw(Graphics2D g, DrawContext dc)
    {
      try { drawInner(g, dc); } catch (Throwable t) { lastError = String.valueOf(t); }
      if (!lastError.isEmpty()) { Rectangle b = dc.getBounds(); g.setFont(new Font("SansSerif", Font.PLAIN, 11)); g.setColor(new Color(220, 38, 38)); String e = "Tested Levels error: " + lastError; g.drawString(e, b.x + b.width - g.getFontMetrics().stringWidth(e) - 8, b.y + b.height - 8); }
    }
  }
  private void drawInner(Graphics2D g, DrawContext dc)
  {
    Settings s = getSettings(); Rectangle b = dc.getBounds(); Result r = res; Levels v = r.lv;
    g.setRenderingHint(RenderingHints.KEY_TEXT_ANTIALIASING, RenderingHints.VALUE_TEXT_ANTIALIAS_ON); g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
    Font f = s.getFont(FONT) != null && s.getFont(FONT).getFont() != null ? s.getFont(FONT).getFont() : new Font("SansSerif", Font.PLAIN, 11); g.setFont(f); FontMetrics fm = g.getFontMetrics();
    Color bg = dc.getDefaults() != null ? dc.getDefaults().getBackgroundColor() : null; boolean dark = bg != null && lum(bg) < 0.4;
    Color cl = pick(s, C_LVN, D_LVN, bg), cp = pick(s, C_PD, D_PD, bg), ct = dark ? new Color(170, 170, 170) : new Color(90, 90, 90);
    List<String> info = new ArrayList<>();
    if (v == null) info.add("Tested Levels: " + (r.note.isEmpty() ? "working..." : r.note));
    else {
      info.add("Tested Levels  ·  set at 6 pm, they don't move"); if (!r.note.isEmpty()) info.add(r.note);
      DataSeries ds = dc.getDataContext() == null ? null : dc.getDataContext().getDataSeries(); double near = Double.MAX_VALUE;
      if (ds != null && ds.size() > 0) for (double p : v.lvn) near = Math.min(near, Math.abs(p - ds.getClose(ds.size() - 1)));
      if (r.note.isEmpty() && s.getBoolean(S_LVN, true)) { if (v.lvn.length == 0) info.add("No 10-day thin spot today"); else if (near < 1e8 && near > 300) info.add(String.format(Locale.US, "Nearest thin spot is %,.0f points away", near)); }
      Score q = r.score;
      if (s.getBoolean(SCORE, true) && q != null && q.days > 0) {
        double e1 = 1.645 * Math.sqrt(0.25 / Math.max(1, q.lvnN)) * 0.95, e2 = 1.645 * 1.4 / Math.sqrt(Math.max(1, q.recN));   // 90% margin of error
        info.add(String.format(Locale.US, "LVN bounce %.0f%% vs %.0f%% for moved lines  (±%.0f, %d touches, %d days): %s", 100 * q.lvn, 100 * q.lvnMoved, 100 * e1, q.lvnN, q.days, verdict(q.lvn - q.lvnMoved, e1, q.lvnN)));
        info.add(String.format(Locale.US, "Prior day reclaim %+.2fR vs %+.2fR for moved lines  (±%.2f, %d trades): %s", q.rec, q.recMoved, e2, q.recN, verdict(q.rec - q.recMoved, e2, q.recN)));
      }
    }
    int infoBottom = b.y + info.size() * fm.getHeight() + 10;
    if (v != null) {
      double half = s.getDouble(HALF, 2.5); int fill = s.getInteger(FILL, 26); boolean lab = s.getBoolean(LABELS, true);
      int x0 = Math.max(b.x, Math.min(b.x + b.width - 60, dc.translateTime(sessionStart(v.day))));
      if (s.getBoolean(S_LVN, true)) for (double p : v.lvn) zone(g, dc, b, x0, infoBottom, p, half, cl, fill, lab ? "10-day LVN  " + price(p) : "", dark);
      if (s.getBoolean(S_PD, true)) { zone(g, dc, b, x0, infoBottom, v.pdh, half, cp, fill, lab ? "Prior day high  " + price(v.pdh) : "", dark); zone(g, dc, b, x0, infoBottom, v.pdl, half, cp, fill, lab ? "Prior day low  " + price(v.pdl) : "", dark); }
      if (s.getBoolean(MARKS, true) && s.getBoolean(S_PD, true)) for (Mark m : r.marks) {
        int x = dc.translateTime(m.time), y = dc.translateValue(m.price); if (x < b.x || x > b.x + b.width) continue;
        Color c = m.up ? pick(s, C_UP, D_UP, bg) : pick(s, C_DN, D_DN, bg); int k = m.up ? 1 : -1; g.setColor(c);
        g.fillPolygon(new Polygon(new int[] {x - 5, x + 5, x}, new int[] {y + k * 13, y + k * 13, y + k * 5}, 3));
        String t = "reclaim, stop " + price(m.stop); g.drawString(t, x - fm.stringWidth(t) / 2, m.up ? y + 15 + fm.getAscent() : y - 17);
      }
    }
    int w = 0; for (String t : info) w = Math.max(w, fm.stringWidth(t));
    g.setColor(alpha(bg == null ? Color.WHITE : bg, 88)); g.fillRect(b.x + b.width - w - 14, b.y, w + 14, info.size() * fm.getHeight() + 10); g.setColor(ct);
    for (int i = 0; i < info.size(); i++) g.drawString(info.get(i), b.x + b.width - fm.stringWidth(info.get(i)) - 8, b.y + fm.getAscent() + 6 + i * fm.getHeight());
  }
  static String verdict(double diff, double margin, int n) { return n < 100 ? "can't tell yet" : diff > margin ? "better" : diff < -margin ? "worse" : "can't tell yet"; }
  static String price(double p) { return String.format(Locale.US, "%,.2f", Math.round(p * 4) / 4.0); }
  static void zone(Graphics2D g, DrawContext dc, Rectangle b, int x0, int infoBottom, double p, double half, Color c, int fill, String label, boolean dark)
  {
    if (Double.isNaN(p)) return;
    int yt = dc.translateValue(p + half), yb = dc.translateValue(p - half), ym = dc.translateValue(p); if (yb < b.y || yt > b.y + b.height) return;
    int w = b.x + b.width - x0; Stroke old = g.getStroke();
    g.setColor(alpha(c, fill)); g.fillRect(x0, yt, w, Math.max(2, yb - yt));
    if (yb - yt >= 5) { g.setColor(alpha(c, 70)); g.drawLine(x0, yt, x0 + w, yt); g.drawLine(x0, yb, x0 + w, yb); }
    g.setColor(alpha(c, 90)); g.setStroke(new BasicStroke(1f, BasicStroke.CAP_BUTT, BasicStroke.JOIN_MITER, 10f, new float[] {5f, 4f}, 0f)); g.drawLine(x0, ym, x0 + w, ym); g.setStroke(old);
    if (!label.isEmpty()) { g.setColor(mix(c, dark ? Color.WHITE : Color.BLACK, 0.35)); g.drawString(label, b.x + b.width - g.getFontMetrics().stringWidth(label) - 8, yt - 3 - g.getFontMetrics().getAscent() < infoBottom ? Math.max(yb, infoBottom) + g.getFontMetrics().getAscent() + 2 : yt - 3); }
  }
}
