package com.creo.studies;

import java.awt.BasicStroke;
import java.awt.Color;
import java.awt.Font;
import java.awt.FontMetrics;
import java.awt.Graphics2D;
import java.awt.Rectangle;
import java.awt.RenderingHints;
import java.awt.Stroke;
import java.io.File;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.time.Instant;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.ZoneId;
import java.time.ZonedDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.TreeSet;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

import com.motivewave.platform.sdk.common.DataContext;
import com.motivewave.platform.sdk.common.DataSeries;
import com.motivewave.platform.sdk.common.Defaults;
import com.motivewave.platform.sdk.common.DrawContext;
import com.motivewave.platform.sdk.common.Instrument;
import com.motivewave.platform.sdk.common.NVP;
import com.motivewave.platform.sdk.common.Settings;
import com.motivewave.platform.sdk.common.desc.BooleanDescriptor;
import com.motivewave.platform.sdk.common.desc.ColorDescriptor;
import com.motivewave.platform.sdk.common.desc.DiscreteDescriptor;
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
 * NYL GEX + DEX: the biggest gamma (GEX) and delta (DEX) strikes of QQQ and NDX as zones on NQ, plus round-number zones.
 *
 * One small file per day is downloaded (docs/data/gexdex/<day>.json, built by gexdex.py around 6:40 am ET and never changed
 * after). The file already holds NQ prices, so every chart and timeframe shows the same zones and nothing moves during the day.
 * From 6:30 am ET a day uses its own levels; before that, the previous trading day's (that is what was known then).
 * Only extra step here: in contract roll week the file's NQ contract and the chart's can differ by ~1%, so prices are scaled once
 * by chart / file at 6:05-6:25 am. Any difference under 0.3% is ignored (exactly 1.0), so it never adds noise.
 */
@StudyHeader(
    namespace = "com.creo",
    id = "NYL_GEXDEX",
    name = "NYL GEX + DEX (QQQ + NDX)",
    label = "GEX+DEX",
    desc = "Biggest QQQ and NDX gamma / delta strikes and round numbers as zones on NQ",
    menu = "Creo",
    overlay = true,
    studyOverlay = true,
    signals = false,
    requiresBarUpdates = true)
public class NylGexDex extends Study
{
  static final String SHOW_GEX = "showGex", SHOW_DEX = "showDex", USE_QQQ = "useQqq", USE_NDX = "useNdx", TOP_N = "topN",
      SHOW_WALLS = "showWalls", SHOW_FLIP = "showFlip", ROUND_ON = "roundOn", ROUND_STEP = "roundStep", PAST = "pastDays",
      HALF = "half", BIG_HALF = "bigHalf", MERGE = "merge", FILL = "fill", BORDER = "border", MID = "mid", LABELS = "labels", PRICES = "prices",
      INFO = "info", C_GEX = "cGex", C_DEX = "cDex", C_BOTH = "cBoth", C_ROUND = "cRound", C_FLIP = "cFlip", FONT = "font";
  static final Color D_GEX = new Color(95, 99, 115), D_DEX = new Color(86, 178, 208), D_BOTH = new Color(32, 74, 135),
      D_ROUND = new Color(150, 150, 150), D_FLIP = new Color(217, 119, 6);

  static final ZoneId ET = ZoneId.of("America/New_York");
  static final LocalTime READY = LocalTime.of(6, 30);
  static final String BASE = System.getProperty("nyl.gexdex.url", "https://2kcreo.github.io/nyl-strikes/data/gexdex/");
  static final DateTimeFormatter DAY_FMT = DateTimeFormatter.ofPattern("EEE MMM d", Locale.US);

  static final int GEX = 1, DEX = 2, ROUND = 4, FLIP = 8;

  // ---- shared by every chart in MotiveWave, so all of them always show the same thing ----
  static final Map<LocalDate, DayData> DAYS = new ConcurrentHashMap<>();
  static final Map<String, Double> FACTOR = new ConcurrentHashMap<>();         // "symbol|day" -> chart contract / file contract
  static volatile TreeSet<LocalDate> index = new TreeSet<>();
  static volatile long indexAt = 0;
  static volatile String netError = "";
  static final Map<LocalDate, Long> TRIED = new ConcurrentHashMap<>();
  static final ExecutorService NET = Executors.newSingleThreadExecutor(r -> { Thread t = new Thread(r, "nyl-gexdex"); t.setDaemon(true); return t; });

  static final class Lv { String src; double k, nq; int gexRank = 99, dexRank = 99; boolean callWall, putWall; }
  static final class DayData {
    LocalDate day; final List<Lv> levels = new ArrayList<>(); final List<double[]> nqf = new ArrayList<>();
    double qFlip = Double.NaN, nFlip = Double.NaN, qGex = Double.NaN, nGex = Double.NaN;
  }
  static final class Zone { double lo, hi, mid; int kind, round; boolean big; String label = ""; }

  private volatile String lastError = "";
  private long checkedAt = 0;

  // =====================================================================================================
  //  Settings
  // =====================================================================================================
  @Override
  public void initialize(Defaults defaults)
  {
    SettingsDescriptor sd = new SettingsDescriptor();
    setSettingsDescriptor(sd);

    SettingTab tab = sd.addTab("Levels");
    SettingGroup g = tab.addGroup("Options levels (load by themselves every morning)");
    g.addRow(new BooleanDescriptor(SHOW_GEX, "GEX (gamma)", true), new BooleanDescriptor(SHOW_DEX, "DEX (delta)", true));
    g.addRow(new BooleanDescriptor(USE_QQQ, "QQQ", true), new BooleanDescriptor(USE_NDX, "NDX", true));
    g.addRow(new IntegerDescriptor(TOP_N, "Biggest strikes of each to show", 5, 1, 8, 1));
    g.addRow(new BooleanDescriptor(SHOW_WALLS, "Always show the call wall and put wall", true));
    g.addRow(new BooleanDescriptor(SHOW_FLIP, "Gamma flip", true));
    g = tab.addGroup("Round numbers");
    g.addRow(new BooleanDescriptor(ROUND_ON, "Show round numbers", true),
             new DiscreteDescriptor(ROUND_STEP, "every", "100", List.of(new NVP("100 points", "100"), new NVP("500 points", "500"), new NVP("1000 points", "1000"))));
    g = tab.addGroup("Past days");
    g.addRow(new IntegerDescriptor(PAST, "Also draw this many past days", 0, 0, 20, 1));

    tab = sd.addTab("Look");
    g = tab.addGroup("Zones");
    g.addRow(new DoubleDescriptor(HALF, "Zone size +/- points", 2.5, 0.25, 50, 0.25), new DoubleDescriptor(BIG_HALF, "Big zones +/- points", 5.0, 0.25, 50, 0.25));
    g.addRow(new DoubleDescriptor(MERGE, "Join levels within (points)", 5.0, 0, 50, 0.25));
    g.addRow(new IntegerDescriptor(FILL, "Fill strength %", 22, 0, 100, 1), new BooleanDescriptor(BORDER, "Borders", true), new BooleanDescriptor(MID, "50% line", true));
    g = tab.addGroup("Colours");
    g.addRow(new ColorDescriptor(C_GEX, "GEX", D_GEX), new ColorDescriptor(C_DEX, "DEX", D_DEX));
    g.addRow(new ColorDescriptor(C_BOTH, "GEX + DEX on the same strike", D_BOTH));
    g.addRow(new ColorDescriptor(C_ROUND, "Round numbers", D_ROUND), new ColorDescriptor(C_FLIP, "Gamma flip", D_FLIP));
    g = tab.addGroup("Text");
    g.addRow(new BooleanDescriptor(LABELS, "Labels", true), new BooleanDescriptor(PRICES, "NQ price on labels", false));
    g.addRow(new BooleanDescriptor(INFO, "Info lines (top right)", true));
    g.addRow(new FontDescriptor(FONT, "Font", new Font("SansSerif", Font.PLAIN, 11)));

    setRuntimeDescriptor(createRD());
  }

  // =====================================================================================================
  //  Life cycle
  // =====================================================================================================
  @Override
  protected void calculateValues(DataContext ctx)
  {
    clearFigures();
    addFigure(new Fig());
    try { load(ctx, true); }
    catch (Throwable t) { lastError = String.valueOf(t); }
  }

  @Override
  protected void calculate(int index, DataContext ctx) { }

  @Override
  public void onBarUpdate(DataContext ctx)
  {
    long now = System.currentTimeMillis();
    if (now - checkedAt > 5_000L) {
      checkedAt = now;
      try { load(ctx, false); }
      catch (Throwable t) { lastError = String.valueOf(t); }
    }
    super.onBarUpdate(ctx);
  }

  // =====================================================================================================
  //  Which day, and getting its file
  // =====================================================================================================
  static long readyAt(LocalDate d) { return ZonedDateTime.of(d, READY, ET).toInstant().toEpochMilli(); }

  /** Replay: the time of the last bar. Live: the clock. */
  static long asOf(DataContext ctx)
  {
    if (!ctx.isReplayMode()) return System.currentTimeMillis();
    DataSeries ds = ctx.getDataSeries();
    return ds == null || ds.size() == 0 ? 0 : ds.getStartTime(ds.size() - 1);
  }

  /** Days to draw, newest first: the current one plus `past` earlier ones. */
  static List<LocalDate> daysFor(long asOf, int past)
  {
    List<LocalDate> out = new ArrayList<>();
    for (LocalDate d : index.descendingSet()) {
      if (readyAt(d) > asOf) continue;
      out.add(d);
      if (out.size() > past) break;
    }
    return out;
  }

  private void load(DataContext ctx, boolean wait) throws Exception
  {
    int past = getSettings().getInteger(PAST, 0);
    long at = asOf(ctx), now = System.currentTimeMillis();
    LocalDate newest = index.isEmpty() ? null : index.last();
    LocalDate today = Instant.ofEpochMilli(now).atZone(ET).toLocalDate();
    boolean missToday = !ctx.isReplayMode() && now >= readyAt(today) && today.getDayOfWeek().getValue() <= 5 && !today.equals(newest);
    long maxAge = index.isEmpty() ? 20_000L : missToday ? 60_000L : 30 * 60_000L;
    boolean needIndex = now - indexAt > maxAge, needDay = false;
    for (LocalDate d : daysFor(at, past)) if (!DAYS.containsKey(d) && now - TRIED.getOrDefault(d, 0L) > 30_000L) needDay = true;
    if (!needIndex && !needDay) return;
    Runnable job = () -> fetch(at, past);
    if (wait) try { NET.submit(job).get(8, java.util.concurrent.TimeUnit.SECONDS); } catch (java.util.concurrent.TimeoutException e) { netError = "still downloading"; }
    else NET.submit(job);
  }

  private static void fetch(long at, int past)
  {
    long now = System.currentTimeMillis();
    try {
      if (index.isEmpty() || now - indexAt > 55_000L) {
        indexAt = now;
        String js;
        try { js = http("index.json"); store("index.json", js); netError = ""; }
        catch (Exception e) { js = read("index.json"); netError = "no internet, using saved levels"; if (js == null) throw e; }
        TreeSet<LocalDate> t = new TreeSet<>();
        for (Object o : (List<?>) new Json(js).value()) t.add(LocalDate.parse((String) o));
        index = t;
      }
      for (LocalDate d : daysFor(at, past)) {
        if (DAYS.containsKey(d)) continue;
        TRIED.put(d, now);
        String f = d + ".json", js = read(f);
        if (js == null) { js = http(f); }
        DayData dd = parse(js);
        if (!dd.levels.isEmpty()) { DAYS.put(d, dd); store(f, js); }
      }
    }
    catch (Exception e) { netError = "couldn't load levels: " + e.getMessage(); }
  }

  static File folder() { return new File(System.getProperty("user.home"), "MotiveWave Extensions/nyl_gexdex"); }
  static String read(String name)
  {
    try { File f = new File(folder(), name); return f.isFile() ? new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8) : null; }
    catch (Exception e) { return null; }
  }
  static void store(String name, String js)
  {
    try {
      folder().mkdirs();
      File tmp = new File(folder(), name + ".tmp");
      Files.write(tmp.toPath(), js.getBytes(StandardCharsets.UTF_8));
      Files.move(tmp.toPath(), new File(folder(), name).toPath(), StandardCopyOption.REPLACE_EXISTING);
    }
    catch (Exception ignore) { }
  }
  static String http(String name) throws Exception
  {
    HttpURLConnection c = (HttpURLConnection) new URL(BASE + name + "?t=" + System.currentTimeMillis() / 60_000L).openConnection();
    c.setConnectTimeout(8000); c.setReadTimeout(10000); c.setUseCaches(false);
    c.setRequestProperty("User-Agent", "NylGexDex");
    try {
      if (c.getResponseCode() != 200) throw new Exception("HTTP " + c.getResponseCode());
      return new String(c.getInputStream().readAllBytes(), StandardCharsets.UTF_8);
    }
    finally { c.disconnect(); }
  }

  static DayData parse(String js) throws Exception
  {
    Map<?, ?> r = (Map<?, ?>) new Json(js).value();
    DayData d = new DayData();
    d.day = LocalDate.parse((String) r.get("day"));
    if (r.get("nqf") instanceof List) for (Object o : (List<?>) r.get("nqf")) { List<?> p = (List<?>) o; d.nqf.add(new double[] {num(p.get(0)) * 1000.0, num(p.get(1))}); }
    for (String src : new String[] {"QQQ", "NDX"}) {
      Map<?, ?> p = (Map<?, ?>) r.get(src);
      if (p == null) continue;
      double fl = p.get("flip") instanceof Map ? num(((Map<?, ?>) p.get("flip")).get("nq")) : Double.NaN, ng = num(p.get("net_gex"));
      if (src.equals("QQQ")) { d.qFlip = fl; d.qGex = ng; } else { d.nFlip = fl; d.nGex = ng; }
      for (Object o : (List<?>) p.get("levels")) {
        Map<?, ?> m = (Map<?, ?>) o; Lv l = new Lv();
        l.src = src; l.k = num(m.get("k")); l.nq = num(m.get("nq"));
        if (m.get("gex_rank") != null) l.gexRank = (int) num(m.get("gex_rank"));
        if (m.get("dex_rank") != null) l.dexRank = (int) num(m.get("dex_rank"));
        if (m.get("walls") instanceof List) { l.callWall = ((List<?>) m.get("walls")).contains("call_wall"); l.putWall = ((List<?>) m.get("walls")).contains("put_wall"); }
        if (l.nq > 0) d.levels.add(l);
      }
    }
    return d;
  }
  static double num(Object o) { return o instanceof Number ? ((Number) o).doubleValue() : Double.NaN; }

  // =====================================================================================================
  //  Contract roll check (1.0 except in roll week)
  // =====================================================================================================
  static double factor(DataSeries ds, String symbol, DayData d)
  {
    String key = symbol + "|" + d.day;
    Double f = FACTOR.get(key);
    if (f != null) return f;
    if (d.nqf.isEmpty() || ds == null || ds.size() < 2) return 1.0;
    List<Double> v = new ArrayList<>();
    for (double[] p : d.nqf) {
      int lo = 0, hi = ds.size() - 1, at = -1;                           // last bar that ended by p[0]
      while (lo <= hi) { int m = (lo + hi) >>> 1; if (ds.getEndTime(m) <= (long) p[0]) { at = m; lo = m + 1; } else hi = m - 1; }
      if (at >= 0 && (long) p[0] - ds.getEndTime(at) <= 3_600_000L) v.add(ds.getClose(at) / p[1]);
    }
    if (v.isEmpty()) return 1.0;                                         // that morning isn't loaded on this chart yet
    Collections.sort(v);
    double x = v.get(v.size() / 2);
    x = Math.abs(x - 1) < 0.003 || Math.abs(x - 1) > 0.05 ? 1.0 : x;
    FACTOR.putIfAbsent(key, x);
    return FACTOR.get(key);
  }

  // =====================================================================================================
  //  Zones
  // =====================================================================================================
  static final class Pt { double p; int kind; String src, txt; }
  static double tick(double p) { return Math.round(p * 4) / 4.0; }
  static String strike(double k) { return k >= 1000 ? String.format(Locale.US, "%,.0f", k) : k == Math.rint(k) ? String.valueOf((long) k) : String.format(Locale.US, "%.2f", k); }
  static String price(double p) { return p == Math.rint(p) ? String.format(Locale.US, "%,.0f", p) : String.format(Locale.US, "%,.2f", p); }

  /** Options zones of one day. Same file + same settings = same zones, on any chart. */
  static List<Zone> zones(DayData d, Settings s, double f)
  {
    boolean gex = s.getBoolean(SHOW_GEX, true), dex = s.getBoolean(SHOW_DEX, true), walls = s.getBoolean(SHOW_WALLS, true);
    boolean q = s.getBoolean(USE_QQQ, true), n = s.getBoolean(USE_NDX, true), prices = s.getBoolean(PRICES, false);
    int top = s.getInteger(TOP_N, 5);
    double half = s.getDouble(HALF, 2.5), big = s.getDouble(BIG_HALF, 5.0), merge = s.getDouble(MERGE, 5.0);
    int step = s.getBoolean(ROUND_ON, true) ? Integer.parseInt(s.getString(ROUND_STEP, "100")) : 0;
    List<Pt> pts = new ArrayList<>();
    for (Lv l : d.levels) {
      if (l.src.equals("QQQ") ? !q : !n) continue;
      boolean wall = gex && walls && (l.callWall || l.putWall);
      int kind = (gex && l.gexRank <= top || wall ? GEX : 0) | (dex && l.dexRank <= top ? DEX : 0);
      if (kind == 0) continue;
      Pt p = new Pt(); p.p = tick(l.nq * f); p.kind = kind; p.src = l.src;
      p.txt = l.src + " " + strike(l.k) + " " + (kind == (GEX | DEX) ? "GEX+DEX" : kind == GEX ? "GEX" : "DEX")
          + (wall ? l.callWall && l.putWall ? " call+put wall" : l.callWall ? " call wall" : " put wall" : "");
      pts.add(p);
    }
    pts.sort(Comparator.comparingDouble(p -> p.p));
    List<Zone> out = new ArrayList<>();
    for (int i = 0; i < pts.size(); ) {
      int j = i;
      while (j + 1 < pts.size() && pts.get(j + 1).p - pts.get(i).p <= merge) j++;
      Zone z = new Zone(); double lo = pts.get(i).p, hi = pts.get(j).p; z.mid = (lo + hi) / 2;
      boolean sawQ = false, sawN = false; List<String> txt = new ArrayList<>();
      for (int a = i; a <= j; a++) { Pt p = pts.get(a); z.kind |= p.kind; txt.add(p.txt); if (p.src.equals("QQQ")) sawQ = true; else sawN = true; }
      z.big = sawQ && sawN;
      if (step > 0) {                                                   // a round number inside the join distance becomes part of the zone
        double r = Math.rint(z.mid / step) * step;
        if (r >= lo - merge && r <= hi + merge) {
          z.kind |= ROUND; z.round = size(r); txt.add(0, price(r)); lo = Math.min(lo, r); hi = Math.max(hi, r); z.mid = (lo + hi) / 2;
          if (z.round >= 500) z.big = true;
        }
      }
      double h = z.big ? big : half;
      z.lo = Math.min(z.mid - h, lo - half); z.hi = Math.max(z.mid + h, hi + half);
      z.label = String.join("  ·  ", txt) + (prices ? "  (" + price(tick(z.mid)) + ")" : "");
      out.add(z); i = j + 1;
    }
    if (gex && s.getBoolean(SHOW_FLIP, true)) {
      if (q && !Double.isNaN(d.qFlip)) out.add(flip("QQQ gamma flip", tick(d.qFlip * f), half, prices));
      if (n && !Double.isNaN(d.nFlip)) out.add(flip("NDX gamma flip", tick(d.nFlip * f), half, prices));
    }
    return out;
  }
  static Zone flip(String t, double p, double half, boolean prices)
  { Zone z = new Zone(); z.kind = FLIP; z.mid = p; z.lo = p - half; z.hi = p + half; z.label = t + (prices ? "  (" + price(p) + ")" : ""); return z; }
  static int size(double r) { return r % 1000 == 0 ? 1000 : r % 500 == 0 ? 500 : 100; }

  // =====================================================================================================
  //  Drawing
  // =====================================================================================================
  static Color alpha(Color c, int pct) { return new Color(c.getRed(), c.getGreen(), c.getBlue(), Math.max(0, Math.min(255, pct * 255 / 100))); }
  static double lum(Color c) { return (0.299 * c.getRed() + 0.587 * c.getGreen() + 0.114 * c.getBlue()) / 255; }
  /** keeps dark colours visible on a dark chart and light ones on a white chart */
  static Color readable(Color c, Color bg)
  {
    if (bg == null) return c;
    double l = lum(c), b = lum(bg);
    if (b < 0.4 && l < 0.45) { double t = 0.45; return mix(c, Color.WHITE, t); }
    if (b > 0.75 && l > 0.85) return mix(c, Color.BLACK, 0.4);
    return c;
  }
  static Color mix(Color a, Color b, double t)
  { return new Color((int) (a.getRed() * (1 - t) + b.getRed() * t), (int) (a.getGreen() * (1 - t) + b.getGreen() * t), (int) (a.getBlue() * (1 - t) + b.getBlue() * t)); }
  static Color pick(Settings s, String id, Color def, Color bg) { Color c = s.getColor(id); return readable(c == null ? def : c, bg); }

  class Fig extends Figure
  {
    @Override public boolean isVisible(DrawContext dc) { return true; }
    @Override public boolean contains(double x, double y, DrawContext dc) { return false; }
    @Override public void draw(Graphics2D g, DrawContext dc)
    {
      try { drawInner(g, dc); }
      catch (Throwable t) { lastError = String.valueOf(t); }
      if (!lastError.isEmpty()) {
        Rectangle b = dc.getBounds(); g.setFont(new Font("SansSerif", Font.PLAIN, 11)); g.setColor(new Color(220, 38, 38));
        String e = "GEX+DEX error: " + lastError; g.drawString(e, b.x + b.width - g.getFontMetrics().stringWidth(e) - 8, b.y + b.height - 8);
      }
    }
  }

  private void drawInner(Graphics2D g, DrawContext dc)
  {
    Settings s = getSettings(); Rectangle b = dc.getBounds(); DataContext ctx = dc.getDataContext(); DataSeries ds = ctx.getDataSeries();
    Instrument ins = ctx.getInstrument(); String sym = ins == null || ins.getSymbol() == null ? "" : ins.getSymbol();
    g.setRenderingHint(RenderingHints.KEY_TEXT_ANTIALIASING, RenderingHints.VALUE_TEXT_ANTIALIAS_ON);
    Font font = s.getFont(FONT) != null && s.getFont(FONT).getFont() != null ? s.getFont(FONT).getFont() : new Font("SansSerif", Font.PLAIN, 11);
    g.setFont(font); FontMetrics fm = g.getFontMetrics();
    Color bg = dc.getDefaults() != null ? dc.getDefaults().getBackgroundColor() : null;
    Color cGex = pick(s, C_GEX, D_GEX, bg), cDex = pick(s, C_DEX, D_DEX, bg), cBoth = pick(s, C_BOTH, D_BOTH, bg), cRound = pick(s, C_ROUND, D_ROUND, bg), cFlip = pick(s, C_FLIP, D_FLIP, bg);
    Color cText = readable(new Color(90, 90, 90), bg);
    boolean info = s.getBoolean(INFO, true);
    if (!sym.toUpperCase(Locale.US).contains("NQ")) { if (info) right(g, fm, b, 0, "GEX+DEX: this one is only for NQ / MNQ charts", cText); return; }

    int fill = s.getInteger(FILL, 22); boolean border = s.getBoolean(BORDER, true), mid = s.getBoolean(MID, true), labels = s.getBoolean(LABELS, true);
    double half = s.getDouble(HALF, 2.5), big = s.getDouble(BIG_HALF, 5.0);
    List<LocalDate> days = daysFor(asOf(ctx), s.getInteger(PAST, 0));
    DayData now = days.isEmpty() ? null : DAYS.get(days.get(0));
    List<Zone> cur = now == null ? new ArrayList<>() : zones(now, s, factor(ds, sym, now));

    String l1, l2 = "";
    if (now == null) l1 = "GEX+DEX: " + (netError.isEmpty() ? "loading levels..." : netError);
    else {
      l1 = "GEX+DEX  ·  " + now.day.format(DAY_FMT) + " levels, set at 6:30 am, they don't move" + (netError.isEmpty() ? "" : "  ·  " + netError);
      LocalDate today = Instant.ofEpochMilli(System.currentTimeMillis()).atZone(ET).toLocalDate();
      if (!ctx.isReplayMode() && !today.equals(now.day)) l1 = "GEX+DEX  ·  " + now.day.format(DAY_FMT) + " levels (newest there is)" + (netError.isEmpty() ? "" : "  ·  " + netError);
      l2 = "Net GEX  QQQ " + money(now.qGex) + "  ·  NDX " + money(now.nGex);
    }
    List<Object[]> roundLabels = new ArrayList<>();
    // round numbers first (under everything), skipping any that is already part of an options zone
    int step = s.getBoolean(ROUND_ON, true) ? Integer.parseInt(s.getString(ROUND_STEP, "100")) : 0;
    List<Rectangle> used = new ArrayList<>();
    if (info) used.add(new Rectangle(b.x + b.width - Math.max(fm.stringWidth(l1), fm.stringWidth(l2)) - 16, b.y, Math.max(fm.stringWidth(l1), fm.stringWidth(l2)) + 16, 2 * fm.getHeight() + 8));
    if (step > 0 && b.height > 20) {
      double vTop = valueAt(dc, b.y, b), vBot = valueAt(dc, b.y + b.height, b), pxPer = b.height / Math.max(1e-9, vTop - vBot);
      while (step < 1000 && step * pxPer < 16) step = step == 100 ? 500 : 1000;           // zoomed far out: keep only the bigger ones
      for (double r = Math.ceil(vBot / step) * step; r <= vTop && r > 0; r += step) {
        boolean taken = false;
        for (Zone z : cur) if ((z.kind & ROUND) != 0 && r >= z.lo && r <= z.hi) taken = true;
        if (taken) continue;
        int sz = size(r); double h = sz >= 1000 ? big : half;
        box(g, dc, b, b.x, b.x + b.width, r - h, r + h, r, cRound, sz >= 1000 ? fill + 8 : sz == 500 ? fill : fill / 2, border && sz >= 500, mid, sz >= 1000);
        if (labels && (sz >= 500 || step * pxPer >= 34)) roundLabels.add(new Object[] {dc.translateValue(r + h), price(r), sz >= 1000});
      }
    }
    // past days: only over their own stretch of the chart, no labels
    for (int i = days.size() - 1; i >= 1; i--) {
      DayData d = DAYS.get(days.get(i)); if (d == null) continue;
      int x1 = Math.max(b.x, dc.translateTime(readyAt(d.day))), x2 = Math.min(b.x + b.width, dc.translateTime(readyAt(days.get(i - 1))));
      if (x2 <= x1) continue;
      for (Zone z : zones(d, s, factor(ds, sym, d))) box(g, dc, b, x1, x2, z.lo, z.hi, z.mid, color(z, cGex, cDex, cBoth, cFlip), fill * 2 / 3, false, mid, false);
    }
    // the current day
    int x0 = days.size() > 1 ? Math.max(b.x, dc.translateTime(readyAt(days.get(0)))) : b.x;
    cur.sort(Comparator.comparingDouble(z -> -z.mid));
    for (Zone z : cur) box(g, dc, b, x0, b.x + b.width, z.lo, z.hi, z.mid, color(z, cGex, cDex, cBoth, cFlip), z.kind == FLIP ? fill / 2 : z.big ? fill + 12 : fill, border && z.kind != FLIP, mid || z.kind == FLIP, z.big);
    if (labels) for (int pass = 0; pass < 2; pass++) for (Zone z : cur) if ((z.kind == FLIP) == (pass == 1))
      label(g, b, used, dc.translateValue(z.hi), z.label, color(z, cGex, cDex, cBoth, cFlip), bg, z.big ? font.deriveFont(Font.BOLD) : font, font);

    for (Object[] o : roundLabels) label(g, b, used, (Integer) o[0], (String) o[1], cRound, bg, (Boolean) o[2] ? font.deriveFont(Font.BOLD) : font, font);

    if (info) { right(g, fm, b, 0, l1, cText); if (!l2.isEmpty()) right(g, fm, b, 1, l2, cText); }
  }
  static String money(double m) { return Double.isNaN(m) ? "-" : (m >= 0 ? "+" : "-") + (Math.abs(m) >= 1000 ? String.format(Locale.US, "$%.1fB", Math.abs(m) / 1000) : String.format(Locale.US, "$%.0fM", Math.abs(m))); }
  static Color color(Zone z, Color gex, Color dex, Color both, Color flip)
  { return z.kind == FLIP ? flip : (z.kind & (GEX | DEX)) == (GEX | DEX) ? both : (z.kind & GEX) != 0 ? gex : dex; }

  /** price at a pixel row, from two known points (the SDK jar we build against only maps price -> pixel) */
  static double valueAt(DrawContext dc, int y, Rectangle b)
  {
    double lo = 0, hi = 1_000_000;                                       // higher price = smaller y
    for (int i = 0; i < 60; i++) { double m = (lo + hi) / 2; if (dc.translateValue(m) > y) lo = m; else hi = m; }
    return (lo + hi) / 2;
  }
  static void box(Graphics2D g, DrawContext dc, Rectangle b, int x1, int x2, double lo, double hi, double mid, Color c, int fill, boolean border, boolean midLine, boolean strong)
  {
    int yt = dc.translateValue(hi), yb = dc.translateValue(lo), ym = dc.translateValue(mid);
    if (yb < b.y || yt > b.y + b.height || x2 <= x1) return;
    int h = Math.max(2, yb - yt); Stroke old = g.getStroke();
    g.setColor(alpha(c, fill)); g.fillRect(x1, yt, x2 - x1, h);
    if (border && h >= 5) { g.setColor(alpha(c, strong ? 75 : 45)); g.setStroke(new BasicStroke(1f)); g.drawLine(x1, yt, x2, yt); g.drawLine(x1, yb, x2, yb); }
    if (midLine || h < 5) {
      g.setColor(alpha(c, strong ? 95 : 70));
      g.setStroke(strong ? new BasicStroke(1.4f) : new BasicStroke(1f, BasicStroke.CAP_BUTT, BasicStroke.JOIN_MITER, 10f, new float[] {5f, 4f}, 0f));
      g.drawLine(x1, ym, x2, ym);
    }
    g.setStroke(old);
  }
  /** right-aligned label sitting on top of its zone; slides left if another label is already there */
  static void label(Graphics2D g, Rectangle b, List<Rectangle> used, int y, String t, Color c, Color bg, Font f, Font base)
  {
    if (t.isEmpty() || y < b.y + 4 || y > b.y + b.height + 10) return;
    g.setFont(f); FontMetrics fm = g.getFontMetrics(); int w = fm.stringWidth(t), h = fm.getAscent();
    Rectangle r = new Rectangle(b.x + b.width - w - 8, y - h - 2, w, h);
    for (int tries = 0; tries < 8; tries++) {
      Rectangle hit = null; for (Rectangle u : used) if (u.intersects(r)) { hit = u; break; }
      if (hit == null) break;
      r.x = hit.x - w - 14;
    }
    if (r.x > b.x) { boolean dark = bg != null && lum(bg) < 0.4; g.setColor(mix(c, dark ? Color.WHITE : Color.BLACK, dark ? 0.35 : 0.3)); g.drawString(t, r.x, y - 3); used.add(r); }
    g.setFont(base);
  }
  static void right(Graphics2D g, FontMetrics fm, Rectangle b, int line, String t, Color c)
  { g.setColor(c); g.drawString(t, b.x + b.width - fm.stringWidth(t) - 8, b.y + fm.getAscent() + 6 + line * fm.getHeight()); }

  // =====================================================================================================
  //  A very small JSON reader (MotiveWave ships none we can rely on)
  // =====================================================================================================
  static final class Json
  {
    private final String s; private int i = 0;
    Json(String s) { this.s = s; }
    Object value() throws Exception
    {
      ws(); char c = s.charAt(i);
      if (c == '{') {
        Map<String, Object> m = new LinkedHashMap<>(); i++; ws();
        if (s.charAt(i) == '}') { i++; return m; }
        while (true) { ws(); String k = str(); ws(); if (s.charAt(i++) != ':') throw new Exception("bad file"); m.put(k, value()); ws(); char d = s.charAt(i++); if (d == '}') return m; if (d != ',') throw new Exception("bad file"); }
      }
      if (c == '[') {
        List<Object> l = new ArrayList<>(); i++; ws();
        if (s.charAt(i) == ']') { i++; return l; }
        while (true) { l.add(value()); ws(); char d = s.charAt(i++); if (d == ']') return l; if (d != ',') throw new Exception("bad file"); }
      }
      if (c == '"') return str();
      if (s.startsWith("true", i)) { i += 4; return true; }
      if (s.startsWith("false", i)) { i += 5; return false; }
      if (s.startsWith("null", i)) { i += 4; return null; }
      int a = i; while (i < s.length() && "+-0123456789.eE".indexOf(s.charAt(i)) >= 0) i++;
      if (a == i) throw new Exception("bad file");
      return Double.parseDouble(s.substring(a, i));
    }
    private String str() throws Exception
    {
      if (s.charAt(i) != '"') throw new Exception("bad file");
      StringBuilder b = new StringBuilder(); i++;
      while (true) {
        char c = s.charAt(i++);
        if (c == '"') return b.toString();
        if (c == '\\') { char e = s.charAt(i++); if (e == 'u') { b.append((char) Integer.parseInt(s.substring(i, i + 4), 16)); i += 4; } else b.append(e == 'n' ? '\n' : e == 't' ? '\t' : e); }
        else b.append(c);
      }
    }
    private void ws() { while (i < s.length() && Character.isWhitespace(s.charAt(i))) i++; }
  }
}
