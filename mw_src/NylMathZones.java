package com.creo.studies;

import java.awt.BasicStroke;
import java.awt.Color;
import java.awt.Font;
import java.awt.FontMetrics;
import java.awt.Graphics2D;
import java.awt.Rectangle;
import java.awt.RenderingHints;
import java.awt.Stroke;
import java.time.Instant;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.ZoneId;
import java.time.ZonedDateTime;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.TreeMap;

import com.motivewave.platform.sdk.common.DataContext;
import com.motivewave.platform.sdk.common.DataSeries;
import com.motivewave.platform.sdk.common.Defaults;
import com.motivewave.platform.sdk.common.DrawContext;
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
 * NYL Math Zones: evenly spaced percent zones around one fixed price (yesterday's 4 pm close, or today's 9:30 open).
 * Everything comes from the chart itself. The zones are fixed for the whole session and never move.
 *
 * The score is the point of it: a "turn" is a high or low that price then left by N points. It counts how many turns landed on
 * a zone, and how many would have landed on the same zones slid to random places. If the two numbers are close, it is spacing, not skill.
 */
@StudyHeader(
    namespace = "com.creo",
    id = "NYL_MATHZONES",
    name = "NYL Math Zones",
    label = "Math Zones",
    desc = "Percent zones around yesterday's close or the 9:30 open, with a score against random zones",
    menu = "Creo",
    overlay = true,
    studyOverlay = true,
    signals = false,
    requiresBarUpdates = true)
public class NylMathZones extends Study
{
  static final String BASE = "base", STEP = "stepPct", HALF = "half", COUNT = "count", FILL = "fill", MID = "mid", PRICES = "prices", FONT = "font",
      SCORE = "score", DOTS = "dots", TURN = "turn", NEAR = "near", C_ZONE = "cZone", C_DOT = "cDot";
  static final Color D_ZONE = new Color(150, 120, 214), D_DOT = new Color(40, 40, 40);
  static final ZoneId ET = ZoneId.of("America/New_York");
  static final LocalTime OPEN = LocalTime.of(9, 30), CLOSE = LocalTime.of(16, 0), ROLL = LocalTime.of(18, 0);

  static final class Turn { long time; double price; boolean high, hit; }
  /** one finished result, built off to the side and swapped in whole, so the drawing never sees half of it */
  static final class Result {
    double base = Double.NaN; String baseText = ""; final List<Turn> today = new ArrayList<>();
    int hits, turns, allHits, allTurns, days; double luck, allLuck;
  }
  private volatile Result res = new Result();
  private volatile String lastError = "";
  private long checkedAt = 0;

  @Override
  public void initialize(Defaults defaults)
  {
    SettingsDescriptor sd = new SettingsDescriptor();
    setSettingsDescriptor(sd);
    SettingTab tab = sd.addTab("Zones");
    SettingGroup g = tab.addGroup("Math");
    g.addRow(new DiscreteDescriptor(BASE, "Start from", "CLOSE", List.of(new NVP("Yesterday's 4 pm close", "CLOSE"), new NVP("Today's 9:30 open", "OPEN"))));
    g.addRow(new DoubleDescriptor(STEP, "A zone every (percent)", 0.08, 0.01, 5, 0.01), new IntegerDescriptor(COUNT, "Zones above / below", 40, 1, 200, 1));
    g.addRow(new DoubleDescriptor(HALF, "Zone size +/- points", 1.75, 0.25, 50, 0.25));
    g = tab.addGroup("Score");
    g.addRow(new BooleanDescriptor(SCORE, "Show the score against random zones", true), new BooleanDescriptor(DOTS, "Mark today's turns that landed on a zone", true));
    g.addRow(new DoubleDescriptor(TURN, "A turn = price left by (points)", 40, 5, 500, 5), new DoubleDescriptor(NEAR, "Landed on = within (points)", 3, 0.25, 50, 0.25));
    tab = sd.addTab("Look");
    g = tab.addGroup("Look");
    g.addRow(new ColorDescriptor(C_ZONE, "Zones", D_ZONE), new ColorDescriptor(C_DOT, "Turn marks", D_DOT));
    g.addRow(new IntegerDescriptor(FILL, "Fill strength %", 38, 0, 100, 1), new BooleanDescriptor(MID, "Dotted middle line", true));
    g.addRow(new BooleanDescriptor(PRICES, "Show prices", true), new FontDescriptor(FONT, "Font", new Font("SansSerif", Font.PLAIN, 11)));
    setRuntimeDescriptor(createRD());
  }

  @Override
  protected void calculateValues(DataContext ctx)
  {
    clearFigures();
    addFigure(new Fig());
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

  private void update(DataContext ctx)
  {
    try { res = compute(ctx.getDataSeries(), getSettings()); lastError = ""; }
    catch (Throwable t) { lastError = String.valueOf(t); }
  }

  // =====================================================================================================
  //  Math
  // =====================================================================================================
  /** trading day of a moment: after 6 pm counts as the next day; Friday evening / weekend counts as Monday */
  static LocalDate session(ZonedDateTime t)
  {
    LocalDate d = t.toLocalTime().isBefore(ROLL) ? t.toLocalDate() : t.toLocalDate().plusDays(1);
    while (d.getDayOfWeek().getValue() > 5) d = d.plusDays(1);
    return d;
  }

  static Result compute(DataSeries ds, Settings s)
  {
    Result r = new Result();
    if (ds == null || ds.size() < 2) return r;
    boolean fromOpen = "OPEN".equals(s.getString(BASE, "CLOSE"));
    double step = s.getDouble(STEP, 0.08) / 100, turn = s.getDouble(TURN, 40), near = s.getDouble(NEAR, 3);
    int count = s.getInteger(COUNT, 40);
    Map<LocalDate, double[]> close = new TreeMap<>();                    // day -> last price at or before 4 pm
    Map<LocalDate, double[]> open = new TreeMap<>();                     // day -> 9:30 open, {price}
    Map<LocalDate, List<Integer>> bars = new TreeMap<>();                // day -> its 9:30-4:00 bars
    for (int i = 0; i < ds.size(); i++) {
      ZonedDateTime a = Instant.ofEpochMilli(ds.getStartTime(i)).atZone(ET), b = Instant.ofEpochMilli(ds.getEndTime(i)).atZone(ET);
      LocalDate d = a.toLocalDate();
      if (d.getDayOfWeek().getValue() > 5 || !b.toLocalDate().equals(d)) continue;
      LocalTime t0 = a.toLocalTime(), t1 = b.toLocalTime();
      if (t0.isBefore(OPEN) || !t0.isBefore(CLOSE)) { if (t0.isBefore(OPEN) && t1.isAfter(OPEN)) open.put(d, new double[] {Double.NaN}); continue; }
      if (!open.containsKey(d)) open.put(d, new double[] {ds.getOpen(i)});
      if (!t1.isAfter(CLOSE)) close.put(d, new double[] {ds.getClose(i)});
      bars.computeIfAbsent(d, k -> new ArrayList<>()).add(i);
    }
    LocalDate cur = session(Instant.ofEpochMilli(ds.getStartTime(ds.size() - 1)).atZone(ET));
    TreeMap<LocalDate, double[]> cl = (TreeMap<LocalDate, double[]>) close;
    r.base = base(cl, open, cur, fromOpen);
    r.baseText = fromOpen ? open.containsKey(cur) ? "9:30 open" : "waiting for the 9:30 open, using yesterday's close" : "yesterday's 4 pm close";
    for (Map.Entry<LocalDate, List<Integer>> e : bars.entrySet()) {
      double p = base(cl, open, e.getKey(), fromOpen);
      if (Double.isNaN(p) || e.getValue().size() < 10) continue;
      double[] z = zones(p, step, count);
      List<Turn> tt = turns(ds, e.getValue(), turn);
      if (tt.isEmpty()) continue;
      int hit = 0; double luck = 0; int n = 0;
      for (Turn t : tt) { t.hit = dist(z, t.price, 0) <= near; if (t.hit) hit++; }
      double gap = p * step;
      for (int k = 1; k < 24; k++) { double sh = gap * k / 24; if (Math.min(sh, gap - sh) < 2 * near && gap > 5 * near) continue; n++; for (Turn t : tt) if (dist(z, t.price, sh) <= near) luck++; }
      luck = n == 0 ? 0 : luck / n;
      r.allHits += hit; r.allTurns += tt.size(); r.allLuck += luck; r.days++;
      if (e.getKey().equals(cur)) { r.today.addAll(tt); r.hits = hit; r.turns = tt.size(); r.luck = luck; }
    }
    return r;
  }
  static double base(TreeMap<LocalDate, double[]> close, Map<LocalDate, double[]> open, LocalDate day, boolean fromOpen)
  {
    if (fromOpen && open.containsKey(day) && !Double.isNaN(open.get(day)[0])) return open.get(day)[0];
    Map.Entry<LocalDate, double[]> c = close.lowerEntry(day);
    return c == null ? Double.NaN : c.getValue()[0];
  }
  static double[] zones(double p, double step, int count)
  { double[] z = new double[2 * count + 1]; for (int k = -count; k <= count; k++) z[k + count] = p * (1 + k * step); return z; }
  static double dist(double[] z, double price, double shift)
  { double b = Double.MAX_VALUE; for (double x : z) b = Math.min(b, Math.abs(x + shift - price)); return b; }

  /** highs and lows that price then left by `size` points */
  static List<Turn> turns(DataSeries ds, List<Integer> ix, double size)
  {
    List<Turn> out = new ArrayList<>(); int dir = 0, hi = ix.get(0), lo = ix.get(0);
    for (int i : ix) {
      if (ds.getHigh(i) > ds.getHigh(hi)) hi = i;
      if (ds.getLow(i) < ds.getLow(lo)) lo = i;
      if (dir >= 0 && ds.getHigh(hi) - ds.getLow(i) >= size && i > hi) { out.add(turn(ds, hi, true)); dir = -1; lo = i; hi = i; }
      else if (dir <= 0 && ds.getHigh(i) - ds.getLow(lo) >= size && i > lo) { out.add(turn(ds, lo, false)); dir = 1; hi = i; lo = i; }
    }
    return out;
  }
  static Turn turn(DataSeries ds, int i, boolean high) { Turn t = new Turn(); t.time = ds.getStartTime(i); t.high = high; t.price = high ? ds.getHigh(i) : ds.getLow(i); return t; }

  // =====================================================================================================
  //  Drawing
  // =====================================================================================================
  static Color alpha(Color c, int pct) { return new Color(c.getRed(), c.getGreen(), c.getBlue(), Math.max(0, Math.min(255, pct * 255 / 100))); }
  static double lum(Color c) { return (0.299 * c.getRed() + 0.587 * c.getGreen() + 0.114 * c.getBlue()) / 255; }
  static Color mix(Color a, Color b, double t)
  { return new Color((int) (a.getRed() * (1 - t) + b.getRed() * t), (int) (a.getGreen() * (1 - t) + b.getGreen() * t), (int) (a.getBlue() * (1 - t) + b.getBlue() * t)); }
  static Color readable(Color c, Color bg)
  { if (bg != null && lum(bg) < 0.4 && lum(c) < 0.45) return mix(c, Color.WHITE, 0.55); return bg != null && lum(bg) > 0.75 && lum(c) > 0.85 ? mix(c, Color.BLACK, 0.4) : c; }

  class Fig extends Figure
  {
    @Override public boolean isVisible(DrawContext dc) { return true; }
    @Override public boolean contains(double x, double y, DrawContext dc) { return false; }
    @Override public void draw(Graphics2D g, DrawContext dc)
    {
      try { drawInner(g, dc); } catch (Throwable t) { lastError = String.valueOf(t); }
      if (!lastError.isEmpty()) {
        Rectangle b = dc.getBounds(); g.setFont(new Font("SansSerif", Font.PLAIN, 11)); g.setColor(new Color(220, 38, 38));
        String e = "Math Zones error: " + lastError; g.drawString(e, b.x + b.width - g.getFontMetrics().stringWidth(e) - 8, b.y + b.height - 8);
      }
    }
  }

  private void drawInner(Graphics2D g, DrawContext dc)
  {
    Settings s = getSettings(); Rectangle b = dc.getBounds(); Result r = res;
    g.setRenderingHint(RenderingHints.KEY_TEXT_ANTIALIASING, RenderingHints.VALUE_TEXT_ANTIALIAS_ON);
    g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
    Font f = s.getFont(FONT) != null && s.getFont(FONT).getFont() != null ? s.getFont(FONT).getFont() : new Font("SansSerif", Font.PLAIN, 11);
    g.setFont(f); FontMetrics fm = g.getFontMetrics();
    Color bg = dc.getDefaults() != null ? dc.getDefaults().getBackgroundColor() : null;
    Color cz = readable(s.getColor(C_ZONE) == null ? D_ZONE : s.getColor(C_ZONE), bg), cd = readable(s.getColor(C_DOT) == null ? D_DOT : s.getColor(C_DOT), bg), ct = readable(new Color(90, 90, 90), bg);
    if (Double.isNaN(r.base)) { right(g, fm, b, 0, "Math Zones: load at least 2 days of data, on 1 hour bars or smaller", ct); return; }
    double half = s.getDouble(HALF, 1.75); int fill = s.getInteger(FILL, 38); boolean mid = s.getBoolean(MID, true), prices = s.getBoolean(PRICES, true);
    Stroke old = g.getStroke(); int lastText = Integer.MIN_VALUE;
    double[] zs = zones(r.base, s.getDouble(STEP, 0.08) / 100, s.getInteger(COUNT, 40));
    int infoBottom = b.y + (s.getBoolean(SCORE, true) ? 3 : 1) * fm.getHeight() + 10;
    for (int k = zs.length - 1; k >= 0; k--) {
      double z = zs[k]; int yt = dc.translateValue(z + half), yb = dc.translateValue(z - half), ym = dc.translateValue(z);
      if (yb < b.y || yt > b.y + b.height) continue;
      g.setColor(alpha(cz, fill)); g.fillRect(b.x, yt, b.width, Math.max(2, yb - yt));
      if (mid && yb - yt >= 5) { g.setColor(alpha(cz, 90)); g.setStroke(new BasicStroke(1f, BasicStroke.CAP_BUTT, BasicStroke.JOIN_MITER, 10f, new float[] {2f, 3f}, 0f)); g.drawLine(b.x, ym, b.x + b.width, ym); g.setStroke(old); }
      if (prices && yt - fm.getAscent() > infoBottom && (lastText == Integer.MIN_VALUE || yt - lastText >= fm.getHeight() + 2)) {
        String t = String.format(Locale.US, "%,.2f", Math.round(z * 4) / 4.0); g.setColor(mix(cz, bg != null && lum(bg) < 0.4 ? Color.WHITE : Color.BLACK, 0.35)); g.drawString(t, b.x + b.width - fm.stringWidth(t) - 8, yt - 3); lastText = yt;
      }
    }
    if (s.getBoolean(DOTS, true)) for (Turn t : r.today) if (t.hit) {
      int x = dc.translateTime(t.time), y = dc.translateValue(t.price) + (t.high ? -9 : 3);
      if (x < b.x || x > b.x + b.width) continue;
      g.setColor(cd); g.fillOval(x - 3, y, 6, 6);
    }
    int lines = !s.getBoolean(SCORE, true) ? 1 : r.allTurns > 0 ? 3 : 2, tw = fm.stringWidth("Math Zones  ·  every 0.08% from waiting for the 9:30 open, using yesterday's close (28,020.25)");
    if (!r.baseText.startsWith("waiting")) tw = fm.stringWidth("Math Zones  ·  every 0.08% from yesterday's 4 pm close (28,020.25)") + 6;
    g.setColor(alpha(bg == null ? Color.WHITE : bg, 88)); g.fillRect(b.x + b.width - tw - 14, b.y, tw + 14, lines * fm.getHeight() + 10);
    right(g, fm, b, 0, String.format(Locale.US, "Math Zones  ·  every %.2f%% from %s (%,.2f)", s.getDouble(STEP, 0.08), r.baseText, r.base), ct);
    if (s.getBoolean(SCORE, true)) {
      right(g, fm, b, 1, r.turns == 0 ? "Today: no turns yet" : String.format(Locale.US, "Today: %d of %d turns hit a zone  ·  random zones: %.1f", r.hits, r.turns, r.luck), ct);
      if (r.allTurns > 0) right(g, fm, b, 2, String.format(Locale.US, "Last %d days: %.0f%% of turns  ·  random zones: %.0f%%", r.days, 100.0 * r.allHits / r.allTurns, 100 * r.allLuck / r.allTurns), ct);
    }
  }
  static void right(Graphics2D g, FontMetrics fm, Rectangle b, int line, String t, Color c)
  { g.setColor(c); g.drawString(t, b.x + b.width - fm.stringWidth(t) - 8, b.y + fm.getAscent() + 6 + line * fm.getHeight()); }
}
