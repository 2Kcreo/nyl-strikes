package com.creo.studies;

import java.awt.AlphaComposite;
import java.awt.BasicStroke;
import java.awt.Color;
import java.awt.Composite;
import java.awt.Font;
import java.awt.FontMetrics;
import java.awt.Graphics2D;
import java.awt.Rectangle;
import java.awt.RenderingHints;
import java.awt.Stroke;
import java.io.File;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneId;
import java.time.ZonedDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.NavigableMap;
import java.util.TreeMap;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import com.motivewave.platform.sdk.common.BarSize;
import com.motivewave.platform.sdk.common.DataContext;
import com.motivewave.platform.sdk.common.DataSeries;
import com.motivewave.platform.sdk.common.Defaults;
import com.motivewave.platform.sdk.common.DrawContext;
import com.motivewave.platform.sdk.common.Instrument;
import com.motivewave.platform.sdk.common.NVP;
import com.motivewave.platform.sdk.common.PathInfo;
import com.motivewave.platform.sdk.common.Settings;
import com.motivewave.platform.sdk.common.desc.BarSizeDescriptor;
import com.motivewave.platform.sdk.common.desc.BooleanDescriptor;
import com.motivewave.platform.sdk.common.desc.ColorDescriptor;
import com.motivewave.platform.sdk.common.desc.DiscreteDescriptor;
import com.motivewave.platform.sdk.common.desc.DoubleDescriptor;
import com.motivewave.platform.sdk.common.desc.FontDescriptor;
import com.motivewave.platform.sdk.common.desc.IntegerDescriptor;
import com.motivewave.platform.sdk.common.desc.PathDescriptor;
import com.motivewave.platform.sdk.common.desc.SettingGroup;
import com.motivewave.platform.sdk.common.desc.SettingTab;
import com.motivewave.platform.sdk.common.desc.SettingsDescriptor;
import com.motivewave.platform.sdk.common.desc.StringDescriptor;
import com.motivewave.platform.sdk.draw.Figure;
import com.motivewave.platform.sdk.study.RuntimeDescriptor;
import com.motivewave.platform.sdk.study.Study;
import com.motivewave.platform.sdk.study.StudyHeader;

/**
 * Stacked -> NQ (NYL + IV walls). Same as the TradingView "Stacked -> NQ" indicator.
 *
 * Box 1: NYL strikes  (QQQ "706 L8", NDX "26300")       -> backtest page Box 1, or NYL Sync
 * Box 2: IV walls     ("706 IVW support 82 L12", NDX 5000+) -> backtest page Box 2, or NYL Sync
 * Every level goes to NQ points (QQQ with NQ/QQQ, NDX with NQ/NDX, same ratio code as
 * "QQQ -> NQ Strike Levels"), levels within a few points of each other are one stack, and only
 * stacks of 2+ are drawn bold. Single levels can be drawn faded.
 * A Box 1 that starts with "BACKTEST" (pasted from the backtest page) is never overwritten by NYL Sync.
 */
@StudyHeader(
    namespace = "com.creo",
    id = "STACKED_NQ",
    name = "Stacked -> NQ (NYL + IVW)",
    label = "Stacked->NQ",
    desc = "NYL strikes and IV walls (QQQ + NDX) on NQ: bold where 2 or more line up",
    menu = "Creo",
    overlay = true,
    studyOverlay = true,
    signals = true,
    requiresBarUpdates = true)
public class StackedNq extends Study
{
  enum Signals { STACK_TOUCH }

  // conversion (same ids as QQQ -> NQ)
  static final String PAIR_BS = "pairBarSize";
  static final String AUTO_NYL = "autoNyl", REPLAY_AUTO = "replayAuto";
  static final String SRC = "src", ETF = "etf", SMOOTH = "smooth", MANUAL = "manual",
      LOCK_ON = "lockOn", LOCK_H = "lockH", LOCK_M = "lockM", ROUND = "roundTick";
  static final String NDX_SRC = "ndxSrc", NDX_BASIS = "ndxBasis", NDX_QQQ = "ndxQqq";
  // levels
  static final String NYL_BOX = "nylBox", IV_BOX = "ivBox", NYL_LAYER = "nylLayer", IV_LAYER = "ivLayer",
      IV_MIN = "ivMin", STACK_PTS = "stackPts", MIN_STACK = "minStack";
  // look
  static final String DRAW_AS = "drawAs", ZONE = "zone", STACK_LINE = "stackLine", SUP_COLOR = "supColor",
      RES_COLOR = "resColor", MIX_COLOR = "mixColor", PAIR_COLOR = "pairColor", SHOW_WHAT = "showWhat", STACK_LBL = "stackLbl", BORDER_ON = "borderOn", MID_ON = "midOn", MID_LINE = "midLine", MID_ZCOL = "midZoneCol", MID_FADE = "midFade", BRD_ZCOL = "brdZoneCol", BRD_FADE = "brdFade",
      LENGTH = "length", LOOKBACK = "lookback", SHOW_PRICE = "showPrice";
  static final String SINGLE_ON = "singleOn", SINGLE_DRAW = "singleDraw", SINGLE_ZONE = "singleZone",
      SINGLE_LINE = "singleLine", SINGLE_FADE = "singleFade", SINGLE_LBL = "singleLbl", SINGLE_NYL = "singleNyl";
  static final String LADDER = "ladder", STEP = "step", COUNT = "count", LADDER_COLOR = "ladderColor",
      FONT = "font", SHOW_INFO = "showInfo", FLOW_SKIP = "flowSkip", FLOW_DIV = "flowDiv",
      NEAR_ON = "nearOn", NEAR_STACKS = "nearStacks", NEAR_SINGLES = "nearSingles",
      EM_ON = "emOn", EM_NEAR = "emNear", EM_LINES = "emLines", EM_MANUAL = "emManual",
      FOCUS = "focus", HIDE_IV1 = "hideIvSingles", ADD_Q5 = "addQ5";
  static final String FOCUS_ALL = "ALL", FOCUS_NDX = "NDX";
  static final String PRESET = "preset", P_BEST = "BEST", P_FEW = "FEW", P_ALL = "ALL", P_CUSTOM = "CUSTOM", P_ONVP = "ONVP", P_MAIN = "MAIN", P_LVL = "LEVELS", P_AMT = "AMT", P_OPT = "OPTIONS";
  static final String LVL_COLOR = "lvlColor", ONVP_ADD = "onvpAdd", VP_COLOR = "vpColor", VP_ON = "vpOnHL", VP_3D = "vp3d", VP_7D = "vp7d";
  /** What each preset sets (keys not listed fall back to the Custom settings). */
  static final Map<String, Map<String, Object>> PRESETS = Map.of(
      P_BEST, Map.ofEntries(Map.entry(FOCUS, FOCUS_NDX), Map.entry(ADD_Q5, true), Map.entry(HIDE_IV1, true), Map.entry(SINGLE_ON, true),
          Map.entry(NEAR_ON, true), Map.entry(NEAR_STACKS, 3), Map.entry(NEAR_SINGLES, 3), Map.entry(EM_ON, true), Map.entry(EM_NEAR, 50.0),
          Map.entry(NYL_LAYER, "12"), Map.entry(IV_LAYER, "12"), Map.entry(IV_MIN, 0), Map.entry(STACK_PTS, 5.0), Map.entry(MIN_STACK, 2)),
      P_FEW, Map.ofEntries(Map.entry(FOCUS, FOCUS_NDX), Map.entry(ADD_Q5, false), Map.entry(HIDE_IV1, true), Map.entry(SINGLE_ON, true),
          Map.entry(NEAR_ON, true), Map.entry(NEAR_STACKS, 2), Map.entry(NEAR_SINGLES, 2), Map.entry(EM_ON, true), Map.entry(EM_NEAR, 50.0),
          Map.entry(NYL_LAYER, "12"), Map.entry(IV_LAYER, "12"), Map.entry(IV_MIN, 0), Map.entry(STACK_PTS, 5.0), Map.entry(MIN_STACK, 2)),
      P_ALL, Map.ofEntries(Map.entry(FOCUS, FOCUS_ALL), Map.entry(ADD_Q5, true), Map.entry(HIDE_IV1, false), Map.entry(SINGLE_ON, true),
          Map.entry(NEAR_ON, false), Map.entry(EM_ON, false), Map.entry(NYL_LAYER, "20"), Map.entry(IV_LAYER, "20"), Map.entry(IV_MIN, 0),
          Map.entry(STACK_PTS, 5.0), Map.entry(MIN_STACK, 2)),
      // Creo's own setup (Dec 22): NDX-led + QQQ layer 5, every zone (no nearest / EM filter), plus Overnight + VP.
      // 6 pm - 8 am ET it switches itself to night mode: 3-day nodes only (see isNight / vpLevels / draw)
      P_MAIN, Map.ofEntries(Map.entry(FOCUS, FOCUS_NDX), Map.entry(ADD_Q5, true), Map.entry(HIDE_IV1, true), Map.entry(SINGLE_ON, true),
          Map.entry(NEAR_ON, false), Map.entry(NEAR_STACKS, 10), Map.entry(NEAR_SINGLES, 10), Map.entry(EM_ON, false), Map.entry(EM_NEAR, 50.0),
          Map.entry(NYL_LAYER, "12"), Map.entry(IV_LAYER, "12"), Map.entry(IV_MIN, 0), Map.entry(STACK_PTS, 5.0), Map.entry(MIN_STACK, 2),
          Map.entry(ONVP_ADD, true), Map.entry(VP_ON, true), Map.entry(VP_3D, true), Map.entry(VP_7D, true)),
      // Dec 25: AMT levels that beat moved lines in the around-the-clock tests + the NYL options zones (same as Main, no VP nodes)
      P_AMT, Map.ofEntries(Map.entry(FOCUS, FOCUS_NDX), Map.entry(ADD_Q5, true), Map.entry(HIDE_IV1, true), Map.entry(SINGLE_ON, true),
          Map.entry(NEAR_ON, false), Map.entry(NEAR_STACKS, 10), Map.entry(NEAR_SINGLES, 10), Map.entry(EM_ON, false), Map.entry(EM_NEAR, 50.0),
          Map.entry(NYL_LAYER, "12"), Map.entry(IV_LAYER, "12"), Map.entry(IV_MIN, 0), Map.entry(STACK_PTS, 5.0), Map.entry(MIN_STACK, 2),
          Map.entry(ONVP_ADD, false)),
      // Dec 25: options levels only - every NDX strike zone + QQQ layer 5, nothing else on the chart
      P_OPT, Map.ofEntries(Map.entry(FOCUS, FOCUS_NDX), Map.entry(ADD_Q5, true), Map.entry(HIDE_IV1, true), Map.entry(SINGLE_ON, true),
          Map.entry(NEAR_ON, false), Map.entry(NEAR_STACKS, 10), Map.entry(NEAR_SINGLES, 10), Map.entry(EM_ON, false), Map.entry(EM_NEAR, 50.0),
          Map.entry(NYL_LAYER, "12"), Map.entry(IV_LAYER, "12"), Map.entry(IV_MIN, 0), Map.entry(STACK_PTS, 5.0), Map.entry(MIN_STACK, 2),
          Map.entry(ONVP_ADD, false)));

  /** Main preset only: 18:00-08:00 ET (by the chart's time, so replay works too) = Asia + London. Tested on NQ:
   *  options levels are random overnight, the overnight high/low is still forming, 7-day nodes add nothing;
   *  3-day nodes were the best overnight level. So at night Main shows only the 3-day nodes. */
  static boolean isNight(DataContext ctx, Settings s)
  {
    if (true) return false;      // Dec 24: Asia / London night mode removed at Creo's request (Main = same levels all day)
    if (!P_MAIN.equals(s.getString(PRESET, P_BEST))) return false;
    long t = chartTime(ctx);
    if (!ctx.isReplayMode()) t = Math.min(t, System.currentTimeMillis());
    ZonedDateTime z = Instant.ofEpochMilli(t).atZone(ET);
    int m = z.getHour() * 60 + z.getMinute();
    return m >= 18 * 60 || m < 8 * 60;
  }
  static Object preset(Settings s, String key)
  {
    String p = s.getString(PRESET, P_BEST);
    Map<String, Object> m = PRESETS.get(p == null ? P_BEST : p);
    return m == null ? null : m.get(key);
  }
  static boolean pB(Settings s, String k, boolean d) { Object v = preset(s, k); return v instanceof Boolean ? (Boolean) v : s.getBoolean(k, d); }
  static int pI(Settings s, String k, int d) { Object v = preset(s, k); return v instanceof Integer ? (Integer) v : s.getInteger(k, d); }
  static double pD(Settings s, String k, double d) { Object v = preset(s, k); return v instanceof Double ? (Double) v : s.getDouble(k, d); }
  static String pS(Settings s, String k, String d) { Object v = preset(s, k); return v instanceof String ? (String) v : s.getString(k, d); }
  static final String CACHE_DIR = "nyl_backtest_v2";          // v2 = day files that carry the expected move

  static final String SRC_AUTO = "AUTO", SRC_WEB = "WEB", SRC_VEX = "VEX", SRC_MANUAL = "MANUAL";
  static final String NSRC_AUTO = "AUTO", NSRC_WEB = "WEB", NSRC_QQQ = "QQQEQ", NSRC_MANUAL = "MANUAL";
  static final String LEN_MIT = "MIT", LEN_LEFT = "LEFT", LEN_WHOLE = "WHOLE";
  static final ZoneId ET = ZoneId.of("America/New_York");
  static final long VEX_FRESH_MS = 15 * 60_000L;
  static final String STAR = "★";

  // ---- parsed levels
  private final List<Nyl> nyl = new ArrayList<>();
  private final List<Ivw> ivw = new ArrayList<>();
  private final Map<String, Integer> lastSignalBar = new HashMap<>();

  // ---- web feeds
  private final Feed etfFeed = new Feed("QQQ");
  private final Feed ndxFeed = new Feed("^NDX");
  private ScheduledExecutorService fetcher;

  private double vexRatio = Double.NaN;
  private long vexStamp = -1;

  // Working values: only updateRatios touches these (under its lock). The chart and the levels read the four
  // published fields below, which are set once at the end - so a redraw can never catch the rough web ratio
  // that is worked out first and then replaced by the 9:30 lock (that was the "levels twitch" bug, fixed in v24).
  private double wRatio = Double.NaN, wNdxRatio = Double.NaN;
  private String wRatioInfo = "", wNdxInfo = "";
  private volatile double ratio = Double.NaN;        // NQ / QQQ
  private volatile String ratioInfo = "";
  private volatile double ndxRatio = Double.NaN;     // NQ / NDX (NaN = via QQQ or manual basis)
  private volatile String ndxInfo = "";
  private volatile String etfName = "QQQ";

  /** An NYL strike: QQQ (layer 5/8/12/20, 0 = not given) or NDX. */
  static final class Nyl
  {
    final double k; final boolean ndx; final int layer;
    Nyl(double k, boolean ndx, int layer) { this.k = k; this.ndx = ndx; this.layer = layer; }
  }

  /** An IV wall. side: 1 support, -1 resistance, 0 mixed. */
  static final class Ivw
  {
    final double k; final boolean ndx; final int side, score, layer;
    Ivw(double k, boolean ndx, int side, int score, int layer) { this.k = k; this.ndx = ndx; this.side = side; this.score = score; this.layer = layer; }
  }

  /** One level in NQ points. type: 0 NYL QQQ, 1 NYL NDX, 2 IVW QQQ, 3 IVW NDX. */
  static final class Item
  {
    final double price, k; final int type, side, score;
    Item(double price, double k, int type, int side, int score) { this.price = price; this.k = k; this.type = type; this.side = side; this.score = score; }
  }

  /** What gets drawn: a stack (2+ lined up) or a single level. side 9 = no IV wall in it. */
  static final class Level
  {
    final double price; final int side, count; final String text; final boolean stack;
    boolean ndx, ivOnly, q5; // has a NYL NDX strike / made only of IV walls / single NYL QQQ strike in layer 5
    Level(double price, int side, int count, String text, boolean stack) { this.price = price; this.side = side; this.count = count; this.text = text; this.stack = stack; }
  }

  /** One web price feed. 1m closes keyed by bar end time; daily closes keyed by 16:00 ET that day. */
  static final class Feed
  {
    volatile String symbol;
    final TreeMap<Long, Double> closes = new TreeMap<>();
    final TreeMap<Long, Double> daily = new TreeMap<>();
    final TreeMap<Long, Double> dailyOpen = new TreeMap<>();   // official open, keyed like daily
    final TreeMap<Long, Double> pre = new TreeMap<>();         // 1m closes 9:00-9:30 ET (pre-market), keyed by minute end
    volatile int version = 0;
    volatile String status = "web: waiting";
    volatile boolean backfilled = false;
    volatile long dailyAt = 0;
    final TreeMap<Long, Double> samples = new TreeMap<>();
    final TreeMap<Long, Double> dailySamples = new TreeMap<>();
    TreeMap<Long, Double> snap = new TreeMap<>();   // copy of closes used for the last rebuild
    long debugAt = 0;
    volatile boolean on1m = false;
    int samplesVersion = -1, samplesSize = -1;
    Feed(String symbol) { this.symbol = symbol; }
    void reset(String sym)
    {
      synchronized (closes) { closes.clear(); daily.clear(); dailyOpen.clear(); pre.clear(); }
      symbol = sym;
      backfilled = false;
      dailyAt = 0;
      version++;
    }
  }

  /** A ratio plus where it came from (shown in the ratio box). */
  static final class Rat
  {
    final double value;
    final String info;
    Rat(double value, String info) { this.value = value; this.info = info; }
  }

  /** The smoothing / lock settings the ratio maths needs. */
  static final class Conf
  {
    final int smooth, lockH, lockM;
    final boolean lock;
    Conf(int smooth, boolean lock, int lockH, int lockM) { this.smooth = smooth; this.lock = lock; this.lockH = lockH; this.lockM = lockM; }
    static Conf of(Settings s)
    {
      return new Conf(60, true, 9, 30);
    }
  }

  // =====================================================================
  //  Settings
  // =====================================================================
  @Override
  public void initialize(Defaults defaults)
  {
    SettingsDescriptor sd = new SettingsDescriptor();
    setSettingsDescriptor(sd);

    SettingTab tab = sd.addTab("Levels");
    SettingGroup g = tab.addGroup("Preset");
    g.addRow(new DiscreteDescriptor(PRESET, "Levels to show", P_BEST, List.of(
        new NVP("Options only: NDX strikes + QQQ layer 5, all zones, nothing else", P_OPT),
        new NVP("Main: NDX strikes + QQQ layer 5, all zones, + Overnight + VP", P_MAIN),
        new NVP("Levels: liquidity (1-min swing highs / lows) + prior day RTH high / low", P_LVL),
        new NVP("AMT + options: prior day / week high-low, POC, value area, overnight, VWAP bands + NYL option zones", P_AMT),
        new NVP("Best (tested): NDX strikes + QQQ layer 5, nearest 3, expected-move filter", P_BEST),
        new NVP("Fewest: NDX strikes only, nearest 2", P_FEW),
        new NVP("Everything: every NYL strike and IV wall, no filters", P_ALL),
        new NVP("Overnight + VP (tested best on NQ): overnight high/low + 3 & 7-day HVN edges / LVNs", P_ONVP),
        new NVP("Custom: use the settings below", P_CUSTOM))));
    g.addRow(new BooleanDescriptor(ONVP_ADD, "Also draw the Overnight + VP levels with the other presets", false));
    g.addRow(new BooleanDescriptor(VP_ON, "Overnight high / low", true),
             new BooleanDescriptor(VP_3D, "3-day nodes", true),
             new BooleanDescriptor(VP_7D, "7-day nodes", true));
    g = tab.addGroup("Today's levels (filled automatically)");
    g.addRow(new BooleanDescriptor(AUTO_NYL, "Live: load today's levels automatically", true));
    g.addRow(new BooleanDescriptor(REPLAY_AUTO, "Replay: load that day's 9:30 levels automatically", true));
    g.addRow(new MultiLineDescriptor(NYL_BOX, "Box 1: NYL strikes (QQQ + NDX)", ""));
    g.addRow(new MultiLineDescriptor(IV_BOX, "Box 2: IV walls (QQQ + NDX)", ""));
    g = tab.addGroup("Custom (only used when the preset is Custom)");
    g.addRow(new DiscreteDescriptor(FOCUS, "Which levels", FOCUS_NDX, List.of(
        new NVP("Only levels with a NYL NDX strike", FOCUS_NDX), new NVP("All levels", FOCUS_ALL))));
    g.addRow(new BooleanDescriptor(ADD_Q5, "Also NYL QQQ layer-5 strikes", true));
    g.addRow(new BooleanDescriptor(HIDE_IV1, "Hide IV-wall singles and IV-wall-only stacks", true));
    g.addRow(new BooleanDescriptor(SINGLE_ON, "Show single levels (not stacked)", true));
    g.addRow(new BooleanDescriptor(NEAR_ON, "Only the nearest zones above and below price", true));
    g.addRow(new IntegerDescriptor(NEAR_STACKS, "Stacks above / below", 3, 1, 50, 1),
             new IntegerDescriptor(NEAR_SINGLES, "Singles above / below", 3, 0, 50, 1));
    g.addRow(new BooleanDescriptor(EM_ON, "Hide zones beyond 1 expected move from the 9:30 open", true));
    g.addRow(new DoubleDescriptor(EM_NEAR, "...but keep zones within (NQ pts) of price", 50.0, 0, 1000, 5));
    g.addRow(new DiscreteDescriptor(NYL_LAYER, "NYL strikes per layer", "12", List.of(
        new NVP("5", "5"), new NVP("8", "8"), new NVP("12", "12"), new NVP("20", "20"))),
             new DiscreteDescriptor(IV_LAYER, "IV walls per side", "12", List.of(
        new NVP("5", "5"), new NVP("8", "8"), new NVP("12", "12"), new NVP("20", "20"))));
    g.addRow(new IntegerDescriptor(IV_MIN, "IV walls: strength at least", 0, 0, 100, 1));
    g.addRow(new DoubleDescriptor(STACK_PTS, "Stacked if within (NQ pts)", 5.0, 0, 50, 0.25),
             new IntegerDescriptor(MIN_STACK, "Stack needs at least", 2, 2, 6, 1));

    tab = sd.addTab("Look");
    g = tab.addGroup("Zones");
    g.addRow(new DiscreteDescriptor(DRAW_AS, "Stacks", "ZONE", List.of(new NVP("Zone", "ZONE"), new NVP("Line", "LINE"), new NVP("Hidden", "HIDE"))),
             new DoubleDescriptor(ZONE, "+/- pts", 5.0, 0, 50, 0.25));
    g.addRow(new DiscreteDescriptor(SINGLE_DRAW, "Singles", "ZONE", List.of(new NVP("Zone", "ZONE"), new NVP("Line", "LINE"), new NVP("Hidden", "HIDE"))),
             new DoubleDescriptor(SINGLE_ZONE, "+/- pts", 2.5, 0, 50, 0.25));
    g = tab.addGroup("Zone borders");
    g.addRow(new BooleanDescriptor(BORDER_ON, "Show zone borders", true));
    g.addRow(new PathDescriptor(STACK_LINE, "Stack border (colour, width, style)", Color.GRAY, 2.0f, null, true, false, false));
    g.addRow(new PathDescriptor(SINGLE_LINE, "Single border (colour, width, style)", Color.GRAY, 1.0f, new float[] {2f, 3f}, true, false, false));
    g.addRow(new BooleanDescriptor(BRD_ZCOL, "Use each zone's colour instead", true),
             new IntegerDescriptor(BRD_FADE, "Fade", 0, 0, 90, 5));
    g = tab.addGroup("50% line (middle of each zone)");
    g.addRow(new BooleanDescriptor(MID_ON, "Show the 50% line", false));
    g.addRow(new PathDescriptor(MID_LINE, "Line (colour, width, style)", Color.GRAY, 1.0f, new float[] {4f, 4f}, true, false, false));
    g.addRow(new BooleanDescriptor(MID_ZCOL, "Use each zone's colour instead", true),
             new IntegerDescriptor(MID_FADE, "Fade", 0, 0, 90, 5));
    g = tab.addGroup("Length");
    g.addRow(new DiscreteDescriptor(LENGTH, "Length", LEN_MIT, List.of(
        new NVP("From the last touch", LEN_MIT), new NVP("Full width", LEN_LEFT), new NVP("Edge to edge", LEN_WHOLE))));
    g = tab.addGroup("Colours");
    g.addRow(new ColorDescriptor(SUP_COLOR, "Support", new Color(34, 197, 94)),
             new ColorDescriptor(RES_COLOR, "Resistance", new Color(239, 68, 68)));
    g.addRow(new ColorDescriptor(MIX_COLOR, "Mixed", new Color(128, 128, 128)),
             new ColorDescriptor(PAIR_COLOR, "No IV wall", Color.BLACK));
    g.addRow(new ColorDescriptor(VP_COLOR, "Overnight + VP levels", new Color(143, 211, 230)));
    g.addRow(new ColorDescriptor(LVL_COLOR, "Levels preset (liquidity + prior day high / low)", new Color(232, 176, 75)));
    g.addRow(new ColorDescriptor(SINGLE_NYL, "Singles", Color.GRAY),
             new IntegerDescriptor(SINGLE_FADE, "Singles fade", 55, 0, 90, 5));
    g = tab.addGroup("Text");
    g.addRow(new DiscreteDescriptor(STACK_LBL, "Stack labels", "FULL", List.of(
        new NVP("Star + what lines up (★2 NYL 640 · NDX 26300)", "FULL"),
        new NVP("No star (NYL 640 · NDX 26300)", "NOSTAR"),
        new NVP("Star only (★2)", "STAR"),
        new NVP("None", "NONE"))),
             new BooleanDescriptor(SINGLE_LBL, "Single labels", true));
    g.addRow(new BooleanDescriptor(SHOW_PRICE, "NQ price on labels", false),
             new BooleanDescriptor(EM_LINES, "Expected-move lines", true));
    g.addRow(new BooleanDescriptor(LADDER, "QQQ strike numbers", true),
             new IntegerDescriptor(COUNT, "how many", 8, 1, 60, 1));
    g.addRow(new ColorDescriptor(LADDER_COLOR, "Text colour", new Color(110, 110, 110)),
             new FontDescriptor(FONT, "Font", new Font("SansSerif", Font.PLAIN, 11)));
    g.addRow(new BooleanDescriptor(SHOW_INFO, "Info box (top right)", true));

    setRuntimeDescriptor(createRD());
  }

  // =====================================================================
  //  Lifecycle
  // =====================================================================
  @Override
  protected void calculateValues(DataContext ctx)
  {
    clearFigures();
    addFigure(new StackFigure());
    try { calcInner(ctx); }
    catch (Throwable t) { report("calculate", t); }
  }

  private void calcInner(DataContext ctx)
  {
    lastSignalBar.clear();
    nylStamp = -1; ivStamp = -1;
    loadNyl(ctx);
    Settings s = getSettings();
    Instrument ins = ctx.getInstrument();
    String root = ins == null || ins.getSymbol() == null ? "" : ins.getSymbol().toUpperCase();
    String etfSet = "AUTO";
    if ("AUTO".equals(etfSet)) etfName = (root.startsWith("ES") || root.startsWith("MES")) ? "SPY" : "QQQ";
    else etfName = etfSet;
    if (!etfName.equals(etfFeed.symbol)) etfFeed.reset(etfName);
    etfFeed.samplesVersion = -1;
    ndxFeed.samplesVersion = -1;
    ensureFetcher();
    updateRatios(ctx);

    nyl.clear(); nyl.addAll(parseNyl(s.getString(NYL_BOX, "")));
    emPct = parseEm(s.getString(NYL_BOX, ""));
    ivw.clear(); ivw.addAll(parseIv(s.getString(IV_BOX, "")));
  }

  /** Ask MotiveWave to also load 1-minute NQ bars, so the ratio is worked out minute by minute
   *  no matter what the chart is on (15m, volume, range...). Same as the TradingView script. */
  @Override
  public List<BarSize> getBarSizes()
  {
    List<BarSize> list = new ArrayList<>(super.getBarSizes());
    try {
      BarSize m1 = BarSize.getBarSize(1);
      if (m1 != null && !list.contains(m1)) list.add(m1);
    }
    catch (Throwable ignore) {}
    return list;
  }

  /** Why the last pairing used chart bars instead of 1-minute bars (shown in the check file). */
  private static volatile String pairNote = "";

  /** 1-minute NQ bars if MotiveWave has them loaded, else the chart's own bars. */
  private DataSeries pairingSeries(DataContext ctx)
  {
    DataSeries chart = ctx.getDataSeries();
    try {
      BarSize cb = ctx.getChartBarSize();
      if (cb != null && cb.isLinear() && cb.getIntervalMinutes() == 1) { pairNote = "chart is 1m"; return chart; }
      BarSize want = null;
      if (want == null) want = BarSize.getBarSize(1);
      DataSeries m1 = ctx.getDataSeries(want);
      if (m1 == null) { pairNote = "1m series not available"; return chart; }
      if (m1.size() == 0) { pairNote = "1m series still loading"; return chart; }
      pairNote = "1m bars: " + m1.size();
      return m1;
    }
    catch (Throwable t) { pairNote = "1m error: " + t.getClass().getSimpleName(); }
    return chart;
  }

  @Override
  protected void calculate(int index, DataContext ctx) { /* all work done in calculateValues / onBarUpdate */ }

  @Override
  public void onBarUpdate(DataContext ctx)
  {
    long now = System.currentTimeMillis();
    if (now - nylCheckedAt > 5_000L) {          // look for a new NYL list every 5 s
      nylCheckedAt = now;
      if (loadNyl(ctx)) { calculateValues(ctx); }
    }
    try { updateRatios(ctx); }
    catch (Throwable t) { report("bar update", t); }
    super.onBarUpdate(ctx);
  }

  // =====================================================================
  //  Options flow link: read heavy-volume strikes from NYL Flow, and share the
  //  stack zones with the "Options Flow (NQ)" study (stacknq_zones.txt).
  // =====================================================================
  private volatile double[] heavyStrikes = new double[0];
  private volatile List<long[]> flowMarks = new ArrayList<>();
  private long marksStamp = -1;
  private long flowCheckedAt = 0, heavyStamp = -1;
  private String zonesWritten = "";

  private void flowFiles(DataContext ctx)
  {
    long now = System.currentTimeMillis();
    if (now - flowCheckedAt < 5_000L) return;
    flowCheckedAt = now;
    File dir = new File(System.getProperty("user.home"), "MotiveWave Extensions");
    File hf = new File(dir, "nyl_flow_strikes.txt");
    if (hf.exists() && hf.lastModified() != heavyStamp) {
      heavyStamp = hf.lastModified();
      try {
        double[] h = new double[0];
        for (String ln : Files.readAllLines(hf.toPath(), StandardCharsets.UTF_8)) {
          if (!ln.startsWith("heavy=")) continue;
          String v = ln.substring(6).trim();
          if (v.isEmpty()) break;
          String[] p = v.split(",");
          h = new double[p.length];
          for (int i = 0; i < p.length; i++) h[i] = Double.parseDouble(p[i].trim());
        }
        heavyStrikes = h;
      }
      catch (Exception ignore) {}
    }
    if (hf.exists() && now - hf.lastModified() > 3 * 60_000L) heavyStrikes = new double[0];   // stale: NYL Flow stopped
    File mf = new File(dir, "nyl_flow_marks.txt");
    if (mf.exists() && mf.lastModified() != marksStamp) {
      marksStamp = mf.lastModified();
      try {
        List<long[]> m = new ArrayList<>();
        for (String ln : Files.readAllLines(mf.toPath(), StandardCharsets.UTF_8)) {
          String[] p = ln.split(",");
          if (p.length == 2 && !p[0].isEmpty() && Character.isDigit(p[0].charAt(0)))
            m.add(new long[] {Long.parseLong(p[0].trim()), Long.parseLong(p[1].trim())});
        }
        flowMarks = m;
      }
      catch (Exception ignore) {}
    }
    Settings s = getSettings();
    boolean zone = "ZONE".equals(s.getString(DRAW_AS, "ZONE"));
    double half = zone ? s.getDouble(ZONE, 5.0) : 0;
    StringBuilder sb = new StringBuilder("# price,half (NQ) of Stacked -> NQ stacks, for Options Flow (NQ)\n");
    for (Level lv : levels(ctx.getInstrument(), s)) if (lv.stack) sb.append(String.format(java.util.Locale.US, "%.2f,%.2f%n", lv.price, half));
    String z = sb.toString();
    if (!z.equals(zonesWritten)) {
      try { Files.write(new File(dir, "stacknq_zones.txt").toPath(), z.getBytes(StandardCharsets.UTF_8)); zonesWritten = z; }
      catch (Exception ignore) {}
    }
  }

  /** True if one of NYL Flow's heavy-volume QQQ strikes sits on this stack. */
  private boolean heavyAt(double price, double half, double r)
  {
    if (Double.isNaN(r)) return false;
    for (double k : heavyStrikes) if (Math.abs(k * r - price) <= half + 2.5) return true;
    return false;
  }

  // =====================================================================
  //  NYL Sync auto-load. NYL Sync (on this computer) writes today's lists to
  //  MotiveWave Extensions/nyl_tradingview.txt (NYL strikes, 12 per layer) and
  //  nyl_ivwalls.txt (IV walls). They go into Box 1 and Box 2 exactly as if pasted.
  //  A Box 1 that starts with "BACKTEST" is a pasted backtest day: left alone.
  // =====================================================================
  private long nylStamp = -1, ivStamp = -1, nylCheckedAt = 0;
  private volatile String nylStatus = "";
  private volatile long nylMod = 0;
  private static final DateTimeFormatter NYL_FMT = DateTimeFormatter.ofPattern("h:mm a").withZone(ZoneId.systemDefault());

  /** Last error, shown on the chart and written to MotiveWave Extensions/stacknq_error.txt. */
  private volatile String lastError = "";
  private void report(String where, Throwable t)
  {
    StackTraceElement[] st = t.getStackTrace();
    String at = st.length > 0 ? " at " + st[0].getMethodName() + ":" + st[0].getLineNumber() : "";
    lastError = where + ": " + t.getClass().getSimpleName() + (t.getMessage() == null ? "" : " " + t.getMessage()) + at;
    try {
      java.io.StringWriter sw = new java.io.StringWriter();
      t.printStackTrace(new java.io.PrintWriter(sw));
      File f = new File(new File(System.getProperty("user.home"), "MotiveWave Extensions"), "stacknq_error.txt");
      Files.write(f.toPath(), (Instant.now() + " " + where + "\n" + sw).getBytes(StandardCharsets.UTF_8));
    }
    catch (Exception ignore) {}
  }

  static boolean isBacktest(String box) { return box != null && box.trim().toUpperCase().startsWith("BACKTEST"); }

  // =====================================================================
  //  Replay auto-load: in replay, fill the boxes with the replayed day's 9:30 lists from
  //  https://2kcreo.github.io/nyl-strikes/data/stacked/<day>.json (cached in
  //  MotiveWave Extensions/nyl_backtest/). A Box 1 you pasted yourself ("BACKTEST ...") wins.
  // =====================================================================
  static final String STACKED_URL = "https://2kcreo.github.io/nyl-strikes/data/stacked/";
  private volatile String replayDay = null;                 // day currently in the boxes from replay
  private final java.util.Set<String> missingDays = java.util.concurrent.ConcurrentHashMap.newKeySet();
  private final java.util.Set<String> fetching = java.util.concurrent.ConcurrentHashMap.newKeySet();

  private boolean loadNyl(DataContext ctx)
  {
    Settings s = getSettings();
    boolean replay = ctx != null && ctx.isReplayMode();
    if (s == null) return false;
    if (!replay) {
      // Live: always today's levels. Today's 9:30 list from the NYL site once it exists (same as replay),
      // NYL Sync's file until then (pre-market). A pasted BACKTEST box is ignored when live.
      if (!s.getBoolean(AUTO_NYL, true)) { nylStatus = ""; return false; }
      String today = LocalDate.now(ET).toString();
      File tc = new File(new File(new File(System.getProperty("user.home"), "MotiveWave Extensions"), CACHE_DIR), today + ".json");
      if (tc.exists()) {
        if (today.equals(replayDay)) return false;
        boolean ch = fillFrom(tc, today, s, "Live ✓  today's 9:30 levels");
        if (ch) replayDay = today;
        return ch;
      }
      long nowMs = System.currentTimeMillis();
      if (nowMs - todayTriedAt > 60_000L) { todayTriedAt = nowMs; fetchDay(today, tc, true); }
      if (replayDay != null) { replayDay = null; nylStamp = -1; ivStamp = -1; }
      return loadNyl(true);
    }
    if (!s.getBoolean(REPLAY_AUTO, true)) return false;
    if (isBacktest(s.getString(NYL_BOX, ""))) { nylStatus = "BACKTEST paste · using your pasted day (empty Box 1 for auto replay levels)"; return false; }
    LocalDate d = Instant.ofEpochMilli(chartTime(ctx)).atZone(ET).toLocalDate();
    String day = d.toString();
    if (day.equals(replayDay)) return false;
    String label = d.format(DateTimeFormatter.ofPattern("EEE MMM d"));
    if (missingDays.contains(day)) { nylStatus = "Replay " + label + ": no NYL levels for this day (closed, or before Aug 3 2026)"; return false; }
    File cache = new File(new File(new File(System.getProperty("user.home"), "MotiveWave Extensions"), CACHE_DIR), day + ".json");
    if (!cache.exists()) {
      nylStatus = "Replay " + label + ": downloading that day's levels...";
      fetchDay(day, cache, false);
      return false;
    }
    boolean ch = fillFrom(cache, day, s, "Replay ✓  " + label + " 9:30 levels loaded automatically");
    if (ch) replayDay = day;
    return ch;
  }

  private long todayTriedAt = 0;

  /** Put a day file's lists into Box 1 and Box 2. */
  private boolean fillFrom(File cache, String day, Settings s, String status)
  {
    try {
      String js = new String(Files.readAllBytes(cache.toPath()), StandardCharsets.UTF_8);
      String ns = jsonStr(js, "nyl"), is = jsonStr(js, "iv");
      if (ns == null || ns.isEmpty()) { cache.delete(); return false; }
      s.setString(NYL_BOX, ns);
      s.setString(IV_BOX, is == null ? "" : is);
      nylStatus = status;
      return true;
    }
    catch (Exception ex) { cache.delete(); return false; }
  }

  /** Download one day's file from the NYL site in the background (today: a missing file just means "not yet"). */
  private void fetchDay(String day, File cache, boolean today)
  {
    if (!fetching.add(day)) return;
    ensureFetcher();
    fetcher.submit(() -> {
      try {
        java.net.HttpURLConnection c = (java.net.HttpURLConnection) new java.net.URL(STACKED_URL + day + ".json").openConnection();
        c.setConnectTimeout(8000); c.setReadTimeout(15000);
        c.setRequestProperty("User-Agent", "StackedNq");
        c.setUseCaches(false);
        int code = c.getResponseCode();
        if (code == 404) { if (!today) missingDays.add(day); }
        else if (code == 200) {
          byte[] b = c.getInputStream().readAllBytes();
          cache.getParentFile().mkdirs();
          File tmp = new File(cache.getPath() + ".tmp");
          Files.write(tmp.toPath(), b);
          Files.move(tmp.toPath(), cache.toPath(), java.nio.file.StandardCopyOption.REPLACE_EXISTING);
        }
        else if (!today) nylStatus = "Couldn't download " + day + " levels (HTTP " + code + "), will retry";
      }
      catch (Exception ex) { if (!today) nylStatus = "Couldn't download " + day + " levels (" + ex.getClass().getSimpleName() + "), will retry"; }
      finally { fetching.remove(day); nylCheckedAt = 0; }
    });
  }

  /** Reads one string field from a small flat JSON object (handles \n, \" and \\). */
  static String jsonStr(String js, String key)
  {
    int k = js.indexOf("\"" + key + "\"");
    if (k < 0) return null;
    int i = js.indexOf(':', k + key.length() + 2);
    if (i < 0) return null;
    i++;
    while (i < js.length() && Character.isWhitespace(js.charAt(i))) i++;
    if (i >= js.length() || js.charAt(i) != '"') return null;
    StringBuilder b = new StringBuilder();
    for (i = i + 1; i < js.length(); i++) {
      char ch = js.charAt(i);
      if (ch == '"') return b.toString();
      if (ch == '\\' && i + 1 < js.length()) {
        char n = js.charAt(++i);
        b.append(n == 'n' ? '\n' : n == 't' ? '\t' : n == 'r' ? '\r' : n);
      }
      else b.append(ch);
    }
    return null;
  }

  /** Fills the two boxes from NYL Sync. Returns true if either box changed. */
  private boolean loadNyl() { return loadNyl(false); }

  private boolean loadNyl(boolean ignoreBacktest)
  {
    Settings s = getSettings();
    if (s == null || !s.getBoolean(AUTO_NYL, true)) { nylStatus = ""; return false; }
    if (!ignoreBacktest && isBacktest(s.getString(NYL_BOX, ""))) { nylStatus = "BACKTEST paste · NYL Sync leaves it alone (empty Box 1 to go live)"; return false; }
    File dir = new File(System.getProperty("user.home"), "MotiveWave Extensions");
    File fn = new File(dir, "nyl_tradingview.txt"), fi = new File(dir, "nyl_ivwalls.txt");
    if (!fn.exists()) { nylStatus = "NYL auto: waiting for NYL Sync (no list file yet)"; return false; }
    long mn = fn.lastModified(), mi = fi.exists() ? fi.lastModified() : 0;
    if (mn == nylStamp && mi == ivStamp) return false;
    nylStamp = mn; ivStamp = mi;
    try {
      String ns = String.join("\n", Files.readAllLines(fn.toPath(), StandardCharsets.UTF_8)).trim();
      String is = fi.exists() ? String.join("\n", Files.readAllLines(fi.toPath(), StandardCharsets.UTF_8)).trim() : "";
      if (ns.isEmpty()) return false;            // empty or half-written file: keep what's there
      boolean changed = false;
      if (!ns.equals(s.getString(NYL_BOX, ""))) { s.setString(NYL_BOX, ns); changed = true; }
      if (!is.isEmpty() && !is.equals(s.getString(IV_BOX, ""))) { s.setString(IV_BOX, is); changed = true; }
      nylMod = mn;
      if (changed || !nylStatus.startsWith("NYL auto ✓"))
        nylStatus = "NYL auto ✓  NYL list + " + (is.isEmpty() ? "no IV walls yet" : "IV walls") + "  ·  loaded " + NYL_FMT.format(Instant.now());
      return changed;
    }
    catch (Exception ex) { return false; }
  }

  @Override
  public void destroy()
  {
    if (fetcher != null) fetcher.shutdownNow();
    fetcher = null;
    super.destroy();
  }

  // =====================================================================
  //  Multi-line text box (MotiveWave's normal text box is one line only,
  //  which squashes pasted lists together)
  // =====================================================================
  static class MultiLineDescriptor extends StringDescriptor
  {
    MultiLineDescriptor(String id, String label, String def) { super(id, label, def); }

    @Override
    public javafx.scene.Node createInputFX(Settings settings, boolean disabled)
    {
      String v = settings.getString(getId());
      if (v == null) v = getDefaultValue();
      javafx.scene.control.TextArea ta = new javafx.scene.control.TextArea(v == null ? "" : v);
      ta.setPrefRowCount(8);
      ta.setPrefColumnCount(30);
      ta.setPrefWidth(340);
      ta.setWrapText(false);
      ta.setPromptText("Paste levels here, one per line");
      ta.textProperty().addListener((obs, o, n) -> settings.setString(getId(), n));
      if (disabled) ta.setDisable(true);
      return ta;
    }
  }


  // =====================================================================
  //  Parsing (same text as the TradingView indicator / backtest page)
  //    Box 1: "706 L8", "675.5 L20", "26300"  (one per line; first number is the strike,
  //           5000+ = NDX, "L8" = NYL layer). A first line "BACKTEST ..." is skipped.
  //    Box 2: "706 IVW support 82 L12", "26300 IVW resistance 60 L8"
  // =====================================================================
  private static final Pattern NUM = Pattern.compile("\\d{1,3}(?:,\\d{3})+(?:\\.\\d+)?|\\d+(?:\\.\\d+)?");
  private static final Pattern LAYER = Pattern.compile("(?i)(?:^|\\s)L(\\d{1,2})(?:\\s|$)");

  /**
   * MotiveWave's text box drops the line breaks when you paste, so "666 L20" + "665 L20" arrive as
   * "666 L20665 L20". This puts the gaps back: the BACKTEST header goes, an "L5/L8/L12/L20" layer tag
   * is split from the strike glued after it, and runs of NDX strikes (5 digits each) are cut apart.
   */
  static List<String> tokens(String raw)
  {
    List<String> out = new ArrayList<>();
    if (raw == null) return out;
    String t = raw.replace("\r", " ").replace("\n", " ");
    t = t.replaceAll("(?i)BACKTEST\\s+[A-Za-z]{3}[- ][A-Za-z]{3}[- ]\\d{2}", " ");   // BACKTEST Mon-Oct-12
    t = t.replaceAll("(?i)BACKTEST", " ");
    t = t.replaceAll("(?i)(?<![A-Za-z])L(20|12|8|5)(?=\\d)", "L$1 ");                 // L20770 -> L20 770
    t = t.replaceAll("(?<=\\d)(?=[A-Za-z])", " ");                                     // 770IVW -> 770 IVW
    for (String w : t.split("[\\s,;\\u00b7\\u2605|]+")) {
      if (w.isEmpty()) continue;
      if (w.matches("\\d{10,}") && w.length() % 5 == 0) {                             // 2736027300 -> 27360 27300
        for (int i = 0; i < w.length(); i += 5) out.add(w.substring(i, i + 5));
      }
      else out.add(w);
    }
    return out;
  }

  static Double num(String w)
  {
    if (!w.matches("\\d+(\\.\\d+)?")) return null;
    try { return Double.parseDouble(w); } catch (NumberFormatException e) { return null; }
  }

  static int layerOf(String w)
  {
    if (w.length() < 2 || Character.toUpperCase(w.charAt(0)) != 'L') return -1;
    try { return Integer.parseInt(w.substring(1)); } catch (NumberFormatException e) { return -1; }
  }

  /** Box 1: QQQ strikes (20-4999, "L8" after one = its layer) and NDX strikes (5000+). */
  /** "EM 1.23%" in Box 1 = the day's expected move as % of price (NaN if missing). */
  static double parseEm(String raw)
  {
    if (raw == null) return Double.NaN;
    java.util.regex.Matcher m = java.util.regex.Pattern.compile("(?i)\\bEM\\s*:?\\s*(\\d+(?:\\.\\d+)?)\\s*%").matcher(raw);
    return m.find() ? Double.parseDouble(m.group(1)) : Double.NaN;
  }

  static List<Nyl> parseNyl(String raw)
  {
    List<Nyl> out = new ArrayList<>();
    List<double[]> tmp = new ArrayList<>();   // {k, ndx, layer}
    double[] cur = null;
    for (String w : tokens(raw)) {
      Double v = num(w);
      if (v != null) {
        if (v < 20 || v > 200000) { cur = null; continue; }
        final double kv = v;
        if (tmp.stream().anyMatch(x -> x[0] == kv)) { cur = null; continue; }
        cur = new double[] {v, v >= 5000 ? 1 : 0, 0};
        tmp.add(cur);
      }
      else if (cur != null && layerOf(w) > 0) cur[2] = layerOf(w);
    }
    for (double[] x : tmp) out.add(new Nyl(x[0], x[1] == 1, (int) x[2]));
    return out;
  }

  /** Box 2: "706 IVW support 82 L12" per wall (NDX walls 5000+). */
  static List<Ivw> parseIv(String raw)
  {
    List<Ivw> out = new ArrayList<>();
    List<double[]> tmp = new ArrayList<>();   // {k, side, score, layer, haveScore}
    double[] cur = null;
    for (String w : tokens(raw)) {
      Double v = num(w);
      String lw = w.toLowerCase();
      if (v != null) {
        if (v > 100 && v <= 200000) {
          final double kv = v;
          if (tmp.stream().anyMatch(x -> x[0] == kv)) { cur = null; continue; }
          cur = new double[] {v, 0, 50, 20, 0};
          tmp.add(cur);
        }
        else if (cur != null && cur[4] == 0 && v >= 0 && v <= 100) { cur[2] = Math.round(v); cur[4] = 1; }
      }
      else if (cur == null) continue;
      else if (lw.startsWith("sup")) cur[1] = 1;
      else if (lw.startsWith("res")) cur[1] = -1;
      else if (lw.startsWith("mix")) cur[1] = 0;
      else if (layerOf(w) > 0) cur[3] = layerOf(w);
    }
    for (double[] x : tmp) out.add(new Ivw(x[0], x[0] >= 5000, (int) x[1], (int) x[2], (int) x[3]));
    return out;
  }

  /** Keeps a color readable on the chart background (e.g. black lines on a dark theme become light). */
  static Color readable(Color c, Color bg)
  {
    if (c == null) c = Color.BLACK;
    if (bg == null) return c;
    double lc = lum(c), lb = lum(bg);
    if (Math.abs(lc - lb) >= 0.3) return c;
    return lb < 0.5 ? new Color(225, 225, 225, c.getAlpha()) : new Color(25, 25, 25, c.getAlpha());
  }

  static double lum(Color c)
  {
    return (0.2126 * c.getRed() + 0.7152 * c.getGreen() + 0.0722 * c.getBlue()) / 255.0;
  }


  // =====================================================================
  //  Ratios
  //  Everything is worked out "as of" the chart's last bar, not the clock,
  //  so it works the same live, with the market closed, and in replay.
  //    1. 1-minute web data up to the chart time (smoothed); if the market
  //       is closed this holds the last session's value
  //    2. daily close ratio (16:00 ET) for older replay dates
  //    3. last good ratio, then the manual ratio
  // =====================================================================
  private double goodRatio = Double.NaN;
  private static final DateTimeFormatter TIME_FMT = DateTimeFormatter.ofPattern("MMM d HH:mm").withZone(ET);
  private static final DateTimeFormatter DATE_FMT = DateTimeFormatter.ofPattern("MMM d").withZone(ET);

  private synchronized void updateRatios(DataContext ctx)
  {
    long asOf = chartTime(ctx);
    // live chart: the bar still forming "ends" in the future (e.g. 10:00 on a 15m bar at 9:48),
    // so don't let the chart time run ahead of the clock (that made it say "held" while live)
    if (!ctx.isReplayMode()) asOf = Math.min(asOf, System.currentTimeMillis());
    updateQqqRatio(ctx, asOf);
    updateNdxRatio(ctx, asOf);
    openLock(ctx, asOf);
    if (ctx.isReplayMode()) {
      wRatioInfo = "replay · " + wRatioInfo;
    }
    ratio = wRatio; ndxRatio = wNdxRatio; ratioInfo = wRatioInfo; ndxInfo = wNdxInfo;
  }


  /** True when today's daily open (Yahoo) hasn't arrived yet after 9:30 ET. */
  private static boolean dailyOpenMissing(Feed f)
  {
    ZonedDateTime z = ZonedDateTime.now(ET);
    if (z.getDayOfWeek().getValue() > 5 || z.getHour() * 60 + z.getMinute() < 9 * 60 + 30 || z.getHour() >= 17) return false;
    long key = ZonedDateTime.of(z.toLocalDate(), java.time.LocalTime.of(16, 0), ET).toInstant().toEpochMilli();
    synchronized (f.closes) { return !f.dailyOpen.containsKey(key); }
  }

  /**
   * Locked at 9:30 the same way as TradingView "Locked daily":
   *   NQ/QQQ = median NQ / QQQ over 9:00-9:29 (pre-market, 1-minute pairs); if there's no
   *            pre-market data (older replay days), NQ's 9:30 open / QQQ's official open
   *   NQ/NDX = that ratio x QQQ prior close / NDX prior close
   * Same on every timeframe, live and in replay. Before 9:30 it uses the last session's lock.
   * Only used when the lock is on at 9:30 and the source isn't Manual.
   */
  private void openLock(DataContext ctx, long asOf)
  {
    Settings s = getSettings();
    Conf c = Conf.of(s);
    if (!c.lock || c.lockH != 9 || c.lockM != 30) return;
    if (SRC_MANUAL.equals(SRC_AUTO) || SRC_VEX.equals(SRC_AUTO)) return;
    DataSeries ds = pairingSeries(ctx);
    if (ds == null || ds.size() == 0) return;
    TreeMap<Long, Double> qo, qc, xc, qp;
    synchronized (etfFeed.closes) { qo = new TreeMap<>(etfFeed.dailyOpen); qc = new TreeMap<>(etfFeed.daily); qp = new TreeMap<>(etfFeed.pre); }
    synchronized (ndxFeed.closes) { xc = new TreeMap<>(ndxFeed.daily); }
    LocalDate d = Instant.ofEpochMilli(asOf).atZone(ET).toLocalDate();
    long lock0 = ZonedDateTime.of(d, java.time.LocalTime.of(9, 30), ET).toInstant().toEpochMilli();
    if (lock0 > asOf) {
      // Before 9:30: the last 30 minutes of NQ / QQQ pre-market pairs up to now (the lock itself is the 9:00-9:29
      // median, so this lands on it at 9:30 and the levels don't jump). Only uses data up to the chart time.
      java.util.List<Double> v0 = new java.util.ArrayList<>();
      for (Map.Entry<Long, Double> e : qp.subMap(asOf - 30 * 60_000L, false, asOf, true).entrySet()) {
        int j = barAt(ds, e.getKey());
        if (j < 0 || Math.abs(ds.getStartTime(j) + 60_000L - e.getKey()) > 1000L) continue;
        double nqc = ds.getClose(j);
        if (nqc > 0 && e.getValue() > 0) v0.add(nqc / e.getValue());
      }
      if (v0.size() >= 10) {
        java.util.Collections.sort(v0);
        int n = v0.size(); double r0 = n % 2 == 1 ? v0.get(n / 2) : (v0.get(n / 2 - 1) + v0.get(n / 2)) / 2.0;
        wRatio = r0; goodRatio = r0; wRatioInfo = "pre-market (running, locks at 9:30)";
        long key0 = ZonedDateTime.of(d, java.time.LocalTime.of(16, 0), ET).toInstant().toEpochMilli();
        Map.Entry<Long, Double> qy = qc.lowerEntry(key0), xy = xc.lowerEntry(key0);
        if (qy != null && xy != null && xy.getValue() > 0 && key0 - xy.getKey() < 6L * 86_400_000L) { wNdxRatio = r0 * qy.getValue() / xy.getValue(); wNdxInfo = wRatioInfo; }
        return;
      }
    }
    for (int back = 0; back < 10; back++, d = d.minusDays(1)) {
      long lockMs = ZonedDateTime.of(d, java.time.LocalTime.of(9, 30), ET).toInstant().toEpochMilli();
      if (lockMs > asOf) continue;                       // today's 9:30 hasn't happened yet
      long key = ZonedDateTime.of(d, java.time.LocalTime.of(16, 0), ET).toInstant().toEpochMilli();
      double r = Double.NaN;
      String how = null;
      // 1. pre-market lock: median NQ / QQQ over 9:00-9:29 (1-minute pairs), needs 10+ pairs
      java.util.List<Double> v = new java.util.ArrayList<>();
      for (Map.Entry<Long, Double> e : qp.subMap(lockMs - 30 * 60_000L, false, lockMs, true).entrySet()) {
        int j = barAt(ds, e.getKey());
        if (j < 0) continue;
        if (Math.abs(ds.getStartTime(j) + 60_000L - e.getKey()) > 1000L) continue;   // the NQ minute ending at the same time
        double nqc = ds.getClose(j);
        if (nqc > 0 && e.getValue() > 0) v.add(nqc / e.getValue());
      }
      if (v.size() >= 10) {
        java.util.Collections.sort(v);
        int n = v.size();
        r = n % 2 == 1 ? v.get(n / 2) : (v.get(n / 2 - 1) + v.get(n / 2)) / 2.0;
        how = "locked pre-market";
      }
      // 2. fallback: NQ 9:30 open / QQQ official open (older replay days with no pre-market data)
      if (Double.isNaN(r)) {
        Double qq = qo.get(key);
        int i = barAt(ds, lockMs) + 1;
        if (qq != null && qq > 0 && i >= 0 && i < ds.size()) {
          long st0 = ds.getStartTime(i);
          double nq = ds.getOpen(i);
          if (st0 >= lockMs && st0 - lockMs <= 5 * 60_000L && nq > 0) { r = nq / qq; how = "locked 9:30 open"; }
        }
      }
      double nr = Double.NaN;
      if (!Double.isNaN(r)) {
        Map.Entry<Long, Double> qy = qc.lowerEntry(key), xy = xc.lowerEntry(key);
        if (qy != null && xy != null && xy.getValue() > 0 && key - xy.getKey() < 6L * 86_400_000L) nr = r * qy.getValue() / xy.getValue();
      }
      // one lock per day for every chart and timeframe: the best one found (pre-market on 1-minute bars
      // beats the 9:30-open fallback) is shared and saved, so a 5m / 15m / range chart can't end up
      // with a slightly different ratio (= every level a few points off) from the 1m chart
      Instrument lins = ctx.getInstrument();
      String lk = etfName + "@" + (lins == null || lins.getSymbol() == null ? "?" : lins.getSymbol().replace(",", "").replace("|", "")) + "|" + d;
      Lock st = sharedLock(lk);
      int q = Double.isNaN(r) ? -1 : ("locked pre-market".equals(how) ? 2 : (chartIsLinear(ctx) ? 1 : 0));
      if (q >= 0 && (st == null || q > st.q || (q == st.q && Double.isNaN(st.nr) && !Double.isNaN(nr)))) { st = new Lock(r, nr, q, how); saveLock(lk, st); }
      if (st == null) continue;
      wRatio = st.r; goodRatio = st.r;
      wRatioInfo = st.how + (back > 0 ? " (" + DATE_FMT.format(Instant.ofEpochMilli(key)) + ")" : "");
      if (!Double.isNaN(st.nr)) { wNdxRatio = st.nr; wNdxInfo = st.how; }
      return;
    }
  }

  // ---- the day's lock, shared by every chart (same JVM) and saved to stacknq_locks.csv
  static final class Lock
  {
    final double r, nr; final int q; final String how;
    Lock(double r, double nr, int q, String how) { this.r = r; this.nr = nr; this.q = q; this.how = how; }
  }
  private static final Map<String, Lock> LOCKS = new java.util.concurrent.ConcurrentHashMap<>();
  private static boolean locksLoaded = false;
  private static File locksFile() { return new File(System.getProperty("user.home"), "MotiveWave Extensions" + File.separator + "stacknq_locks.csv"); }

  private static synchronized Lock sharedLock(String key)
  {
    if (!locksLoaded) {
      locksLoaded = true;
      try {
        File f = locksFile();
        if (f.exists()) for (String line : Files.readAllLines(f.toPath(), StandardCharsets.UTF_8)) {
          String[] p = line.split(",");
          if (p.length < 6 || p[0].startsWith("#")) continue;
          LOCKS.put(p[1] + "|" + p[0], new Lock(Double.parseDouble(p[2]), Double.parseDouble(p[3]), Integer.parseInt(p[4]), p[5]));
        }
      }
      catch (Exception ignore) {}
    }
    return LOCKS.get(key);
  }

  private static synchronized void saveLock(String key, Lock l)
  {
    LOCKS.put(key, l);
    try {
      java.util.TreeMap<String, Lock> all = new java.util.TreeMap<>();
      for (Map.Entry<String, Lock> e : LOCKS.entrySet()) { String[] k = e.getKey().split("\\|"); all.put(k[1] + "," + k[0], e.getValue()); }
      StringBuilder sb = new StringBuilder("# date,etf,NQ/ETF,NQ/NDX,quality(2 pre-market 1m, 1 9:30 open),how\n");
      int skip = Math.max(0, all.size() - 400), i = 0;
      for (Map.Entry<String, Lock> e : all.entrySet()) {
        if (i++ < skip) continue;
        Lock v = e.getValue();
        sb.append(e.getKey()).append(',').append(v.r).append(',').append(v.nr).append(',').append(v.q).append(',').append(v.how).append('\n');
      }
      Files.write(locksFile().toPath(), sb.toString().getBytes(StandardCharsets.UTF_8));
    }
    catch (Exception ignore) {}
  }

  static boolean chartIsLinear(DataContext ctx)
  {
    try { BarSize cb = ctx.getChartBarSize(); return cb != null && cb.isLinear(); }
    catch (Throwable e) { return false; }
  }

  /** End time of the chart's last bar. In replay this is the replay time. */
  private static long chartTime(DataContext ctx)
  {
    DataSeries ds = ctx.getDataSeries();
    if (ds == null || ds.size() == 0) return System.currentTimeMillis();
    int i = ds.size() - 1;
    long t = ds.getEndTime(i);
    return t > 0 ? t : ds.getStartTime(i);
  }

  private void updateQqqRatio(DataContext ctx, long asOf)
  {
    Settings s = getSettings();
    String src = SRC_AUTO;
    double manual = 41.30;

    if (SRC_MANUAL.equals(src)) { wRatio = manual; wRatioInfo = "manual"; return; }

    // VEX / NYL app file: today's live ratio, so only use it on a live chart near "now"
    boolean live = !ctx.isReplayMode() && Math.abs(System.currentTimeMillis() - asOf) < VEX_FRESH_MS;
    if ((SRC_AUTO.equals(src) && "QQQ".equals(etfName)) || SRC_VEX.equals(src)) {
      readVex();
      boolean fresh = !Double.isNaN(vexRatio) && System.currentTimeMillis() - vexStamp < VEX_FRESH_MS;
      if (SRC_VEX.equals(src)) {
        if (!Double.isNaN(vexRatio)) { wRatio = vexRatio; wRatioInfo = fresh ? "VEX app" : "VEX app (old file)"; }
        else { wRatio = manual; wRatioInfo = "manual (no VEX file)"; }
        return;
      }
      if (fresh && live) { wRatio = vexRatio; goodRatio = vexRatio; wRatioInfo = "VEX app"; return; }
    }

    Rat r = feedRatio(ctx, etfFeed, Conf.of(s), asOf);
    if (r != null) { wRatio = r.value; goodRatio = r.value; wRatioInfo = r.info; return; }
    if (!Double.isNaN(goodRatio)) { wRatio = goodRatio; wRatioInfo = "last good ratio (" + etfFeed.status + ")"; return; }
    wRatio = manual;
    wRatioInfo = "manual (" + etfFeed.status + ")";
  }

  private void updateNdxRatio(DataContext ctx, long asOf)
  {
    Settings s = getSettings();
    String src = NSRC_AUTO;
    if (NSRC_WEB.equals(src) || NSRC_AUTO.equals(src)) {
      Rat r = feedRatio(ctx, ndxFeed, Conf.of(s), asOf);
      if (r != null) { wNdxRatio = r.value; wNdxInfo = r.info; return; }
      if (NSRC_WEB.equals(src)) { wNdxRatio = Double.NaN; wNdxInfo = "manual basis (" + ndxFeed.status + ")"; return; }
    }
    wNdxRatio = Double.NaN;
    if (NSRC_MANUAL.equals(src)) { wNdxInfo = "manual basis"; return; }
    wNdxInfo = NSRC_AUTO.equals(src) ? "no live NDX (" + ndxFeed.status + ")" : "set to via QQQ";
  }

  private void readVex()
  {
    File f = new File(System.getProperty("user.home"), "MotiveWave Extensions" + File.separator + "vex_levels.csv");
    if (!f.exists()) { vexRatio = Double.NaN; vexStamp = -1; return; }
    long mod = f.lastModified();
    if (mod == vexStamp) return;
    vexStamp = mod;
    try {
      for (String line : Files.readAllLines(f.toPath(), StandardCharsets.UTF_8)) {
        String[] p = line.trim().split(",");
        if (p.length >= 2 && "ratio".equalsIgnoreCase(p[0].trim())) {
          vexRatio = Double.parseDouble(p[1].trim());
          return;
        }
      }
    }
    catch (Exception ex) { /* keep last value */ }
  }

  /** NQ / feed ratio as of the chart time, or null if there's no web data near that time. */
  private Rat feedRatio(DataContext ctx, Feed f, Conf s, long asOf)
  {
    rebuildSamples(ctx, f);

    // 1-minute data (covers live, nights, weekends and the last ~4 weeks of replay)
    Long end = f.samples.floorKey(asOf + 60_000L);
    if (end != null && asOf - end <= 4L * 86_400_000L) {
      double v = smoothed(f.samples, f.snap, s, end);
      String info;
      if (s.lock) info = "web, locked " + String.format("%d:%02d", s.lockH, s.lockM);
      else if (asOf - end <= 5 * 60_000L) info = "web " + s.smooth + "m";
      else info = "held from " + TIME_FMT.format(Instant.ofEpochMilli(end));
      return new Rat(v, info);
    }

    // daily closes (older replay dates, up to ~2 years back)
    Map.Entry<Long, Double> d = f.dailySamples.floorEntry(asOf);
    if (d != null && asOf - d.getKey() <= 10L * 86_400_000L)
      return new Rat(d.getValue(), "daily close " + DATE_FMT.format(Instant.ofEpochMilli(d.getKey())));
    return null;
  }

  /** Pairs each web close with the NQ price at that moment on this chart. */
  private void rebuildSamples(DataContext ctx, Feed f)
  {
    DataSeries ds = pairingSeries(ctx);
    f.on1m = ds != ctx.getDataSeries() || isOneMinuteChart(ctx);
    if (ds == null || ds.size() == 0) return;
    int v = f.version;
    if (v == f.samplesVersion && ds.size() == f.samplesSize) return;
    f.samplesVersion = v;
    f.samplesSize = ds.size();

    TreeMap<Long, Double> q, d;
    synchronized (f.closes) { q = new TreeMap<>(f.closes); d = new TreeMap<>(f.daily); }
    f.snap = q;
    pairAtBarEnds(ds, q, f.samples);
    writeDebug(ctx, f);
    pair(ds, d, f.dailySamples);
  }

  private static void pair(DataSeries ds, TreeMap<Long, Double> px, TreeMap<Long, Double> out)
  {
    out.clear();
    long first = ds.getStartTime(0);
    for (Map.Entry<Long, Double> e : px.entrySet()) {
      long t = e.getKey();
      if (t <= first) continue;
      int idx = barAt(ds, t);
      if (idx < 0) continue;
      // the NQ bar must cover that moment (or be close to it), otherwise the chart has a gap there
      boolean covers = ds.getEndTime(idx) >= t - 60_000L;
      if (!covers && t - ds.getStartTime(idx) > 30 * 60_000L) continue;
      double nq = ds.getClose(idx);
      double p = e.getValue();
      if (nq > 0 && p > 0) out.put(t, nq / p);
    }
  }

  /**
   * 1-minute pairing, done at each chart bar's END: NQ close of the bar vs the QQQ price at that
   * same minute. Works the same on 1m, 15m, range or tick bars (like TradingView pairing both closes).
   * (Pairing a QQQ minute with the close of a longer bar mixed up to a whole bar of NQ movement
   * into the ratio, which shifted every line on 15m charts.)
   */
  private static void pairAtBarEnds(DataSeries ds, TreeMap<Long, Double> px, TreeMap<Long, Double> out)
  {
    out.clear();
    if (px.isEmpty()) return;
    long firstPx = px.firstKey();
    int n = ds.size();
    for (int i = 0; i < n; i++) {
      long end = ds.getEndTime(i);
      if (end <= 0) end = i + 1 < n ? ds.getStartTime(i + 1) : ds.getStartTime(i);
      if (end + 1000L < firstPx) continue;
      // QQQ minute closes are keyed by minute end; take the last one at or before the bar end
      Map.Entry<Long, Double> q = px.floorEntry(end + 1000L);
      if (q == null) continue;
      // the QQQ price must fall inside this bar (QQQ was trading then, not a night/weekend bar)
      long start = ds.getStartTime(i);
      if (q.getKey() < start - 1000L) continue;
      // finished bars: QQQ price must be within 2 minutes of the bar's close
      // (the bar still forming just uses the latest QQQ minute)
      if (i < n - 1 && end + 1000L - q.getKey() > 2 * 60_000L) continue;
      double nq = ds.getClose(i);
      double p = q.getValue();
      // skip the opening minutes (9:31-9:35): index still uses yesterday's prices for stocks
      // that haven't opened, and ETF opening prints jump around, so the ratio is unreliable there
      if (isOpeningMinute(q.getKey())) continue;
      if (nq > 0 && p > 0) out.put(q.getKey(), nq / p);
    }
  }

  /** Last bar whose start time is before t. */
  private static int barAt(DataSeries ds, long t)
  {
    int lo = 0, hi = ds.size() - 1, ans = -1;
    while (lo <= hi) {
      int mid = (lo + hi) >>> 1;
      if (ds.getStartTime(mid) < t) { ans = mid; lo = mid + 1; }
      else hi = mid - 1;
    }
    return ans;
  }

  /** Average ratio over the smoothing window ending at 'end' (or at the lock time that day). */
  /**
   * Median ratio over the last N minutes of TRADING time ending at 'end' (or at the lock time).
   * Counting trading minutes (not clock minutes) means early in the morning the window still
   * reaches back into yesterday afternoon, the same as TradingView, so a messy open can't swing it.
   * The median ignores the odd bad print.
   */
  private static double smoothed(TreeMap<Long, Double> samples, TreeMap<Long, Double> clock, Conf s, long end)
  {
    if (s.lock) {
      LocalDate day = Instant.ofEpochMilli(end).atZone(ET).toLocalDate();
      long lock = ZonedDateTime.of(day.getYear(), day.getMonthValue(), day.getDayOfMonth(),
          s.lockH, s.lockM, 0, 0, ET).toInstant().toEpochMilli();
      if (end >= lock && samples.floorKey(lock) != null) end = samples.floorKey(lock);
    }
    // walk back N one-minute QQQ prints (regular hours only) to find where the window starts
    int want = Math.max(1, s.smooth);
    long start = end - want * 60_000L;
    if (clock != null && !clock.isEmpty()) {
      int count = 0;
      for (Long k : clock.headMap(end, true).descendingKeySet()) {
        if (isOpeningMinute(k)) continue;
        start = k;
        if (++count >= want) break;
      }
    }
    NavigableMap<Long, Double> w = samples.subMap(start, true, end, true);
    if (w.isEmpty()) { Double v = samples.get(end); return v != null ? v : samples.floorEntry(end).getValue(); }
    double[] v = new double[w.size()];
    int i = 0;
    for (double r : w.values()) v[i++] = r;
    java.util.Arrays.sort(v);
    return v.length % 2 == 1 ? v[v.length / 2] : (v[v.length / 2 - 1] + v[v.length / 2]) / 2.0;
  }

  static boolean isOneMinuteChart(DataContext ctx)
  {
    try { BarSize cb = ctx.getChartBarSize(); return cb != null && cb.isLinear() && cb.getIntervalMinutes() == 1; }
    catch (Throwable e) { return false; }
  }

  /** True for QQQ/NDX minute closes from 9:31 to 9:35 ET (keys are minute END times). */
  static boolean isOpeningMinute(long keyMs)
  {
    ZonedDateTime z = Instant.ofEpochMilli(keyMs).atZone(ET);
    int hm = z.getHour() * 60 + z.getMinute();
    return hm >= 9 * 60 + 31 && hm <= 9 * 60 + 35;
  }

  /**
   * Writes the prices the study is using to "MotiveWave Extensions/qqqnq_check_<symbol>.csv"
   * (live charts only, at most once a minute, last 240 rows) so the ratio can be checked.
   */
  private static void writeDebug(DataContext ctx, Feed f)
  {
    try {
      if (ctx.isReplayMode()) return;
      long now = System.currentTimeMillis();
      if (now - f.debugAt < 60_000L) return;
      f.debugAt = now;
      File dir = new File(System.getProperty("user.home"), "MotiveWave Extensions");
      if (!dir.isDirectory()) return;
      String name = "stacknq_check_" + f.symbol.replace("^", "") + ".csv";
      StringBuilder sb = new StringBuilder();
      sb.append("# written ").append(TIME_FMT.format(Instant.ofEpochMilli(now))).append(" ET, status: ").append(f.status)
        .append(", web closes: ").append(f.snap.size()).append(", paired samples: ").append(f.samples.size()).append(", paired on: ").append(f.on1m ? "1-minute NQ" : "chart bars").append(" (").append(pairNote).append(")").append('\n');
      sb.append("time_et,nq,").append(f.symbol.replace("^", "")).append(",ratio\n");
      DateTimeFormatter tf = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm").withZone(ET);
      int skip = Math.max(0, f.samples.size() - 240), i = 0;
      for (Map.Entry<Long, Double> e : f.samples.entrySet()) {
        if (i++ < skip) continue;
        Double px = f.snap.get(e.getKey());
        if (px == null) continue;
        sb.append(tf.format(Instant.ofEpochMilli(e.getKey()))).append(',')
          .append(String.format("%.2f", e.getValue() * px)).append(',')
          .append(String.format("%.2f", px)).append(',')
          .append(String.format("%.5f", e.getValue())).append('\n');
      }
      Files.write(new File(dir, name).toPath(), sb.toString().getBytes(StandardCharsets.UTF_8));
    }
    catch (Exception ignore) { /* checking file only */ }
  }

  // =====================================================================
  //  Web fetch (background thread)
  //  1m closes (regular hours): ~4 weeks once, then the last 5 days every 30s
  //  daily closes: 2 years, refreshed hourly
  // =====================================================================
  private synchronized void ensureFetcher()
  {
    if (fetcher != null && !fetcher.isShutdown()) return;
    fetcher = Executors.newSingleThreadScheduledExecutor(r -> {
      Thread t = new Thread(r, "QQQ-NQ fetch");
      t.setDaemon(true);
      return t;
    });
    fetcher.scheduleWithFixedDelay(this::fetchAll, 0, 30, TimeUnit.SECONDS);
  }

  private void fetchAll()
  {
    Settings s = getSettings();
    if (s == null) return;
    String src = SRC_AUTO;
    if (SRC_WEB.equals(src) || SRC_AUTO.equals(src)) fetch(etfFeed);
    String nsrc = NSRC_AUTO;
    if (NSRC_WEB.equals(nsrc) || NSRC_AUTO.equals(nsrc)) fetch(ndxFeed);
  }

  private static final Pattern TS = Pattern.compile("\"timestamp\"\\s*:\\s*\\[([^\\]]*)\\]");
  private static final Pattern CL = Pattern.compile("\"close\"\\s*:\\s*\\[([^\\]]*)\\]");

  private static void fetch(Feed f)
  {
    String sym = f.symbol;
    String base = "https://query1.finance.yahoo.com/v8/finance/chart/" + sym.replace("^", "%5E");
    TreeMap<Long, Double> fresh = new TreeMap<>(), freshPre = new TreeMap<>();
    TreeMap<Long, Double> day = null, dopen = null;
    String err = null;

    // one-time backfill: Yahoo keeps 1m data ~30 days, max 7 days per request
    if (!f.backfilled) {
      long now = System.currentTimeMillis() / 1000L;
      boolean any = false;
      for (int w = 4; w >= 1; w--) {
        long p2 = now - (w - 1) * 7L * 86_400L, p1 = p2 - 7L * 86_400L + 60;
        try { getMin(base + "?interval=1m&includePrePost=true&period1=" + p1 + "&period2=" + p2, fresh, freshPre); any = true; }
        catch (Exception ex) { err = msg(ex); }
      }
      if (any) f.backfilled = true;
    }
    try { getMin(base + "?interval=1m&includePrePost=true&range=5d", fresh, freshPre); err = null; }
    catch (Exception ex) { err = msg(ex); }

    if (System.currentTimeMillis() - f.dailyAt > (dailyOpenMissing(f) ? 60_000L : 3_600_000L)) {
      try {
        TreeMap<Long, Double> dd = new TreeMap<>();
        dopen = new TreeMap<>();
        get(base + "?interval=1d&range=2y", dd, true, dopen);
        day = dd;
        f.dailyAt = System.currentTimeMillis();
      }
      catch (Exception ex) { if (err == null && fresh.isEmpty()) err = msg(ex); }
    }

    if (!sym.equals(f.symbol)) return;
    if (fresh.isEmpty() && day == null) { f.status = "web: " + (err == null ? "no data" : err); return; }
    synchronized (f.closes) {
      f.closes.putAll(fresh);
      f.pre.putAll(freshPre);
      f.pre.headMap(System.currentTimeMillis() - 35L * 86_400_000L).clear();
      f.closes.headMap(System.currentTimeMillis() - 35L * 86_400_000L).clear();
      if (day != null) f.daily.putAll(day);
      if (dopen != null) f.dailyOpen.putAll(dopen);
    }
    f.status = err == null ? "web: ok" : "web: " + err;
    f.version++;
  }

  private static String msg(Exception ex)
  {
    return ex.getMessage() != null && ex.getMessage().length() < 40 ? ex.getMessage() : ex.getClass().getSimpleName();
  }

  /**
   * Reads one Yahoo chart response into 'out'.
   * 1m bars are keyed by bar END time; daily bars by 16:00 ET on that date (the cash close).
   */
  /** 1m bars with pre/post: regular-hours closes (end 9:31-16:00) go to 'reg', 9:01-9:30 ends to 'pre'. */
  private static void getMin(String url, TreeMap<Long, Double> reg, TreeMap<Long, Double> pre) throws Exception
  {
    TreeMap<Long, Double> all = new TreeMap<>();
    get(url, all, false);
    for (Map.Entry<Long, Double> e : all.entrySet()) {
      ZonedDateTime z = Instant.ofEpochMilli(e.getKey()).atZone(ET);
      int hm = z.getHour() * 60 + z.getMinute();
      if (hm > 9 * 60 + 30 && hm <= 16 * 60) reg.put(e.getKey(), e.getValue());
      else if (hm > 9 * 60 && hm <= 9 * 60 + 30) pre.put(e.getKey(), e.getValue());
    }
  }

  private static void get(String url, TreeMap<Long, Double> out, boolean daily) throws Exception
  { get(url, out, daily, null); }

  private static final Pattern OP = Pattern.compile("\"open\"\\s*:\\s*\\[([^\\]]*)\\]");

  private static void get(String url, TreeMap<Long, Double> out, boolean daily, TreeMap<Long, Double> opens) throws Exception
  {
    HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
    try {
      c.setConnectTimeout(8000);
      c.setReadTimeout(10000);
      c.setRequestProperty("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64)");
      c.setRequestProperty("Accept", "application/json");
      int code = c.getResponseCode();
      if (code != 200) throw new Exception("HTTP " + code);
      String body;
      try (InputStream in = c.getInputStream()) { body = new String(in.readAllBytes(), StandardCharsets.UTF_8); }
      Matcher mt = TS.matcher(body), mc = CL.matcher(body);
      if (!mt.find() || !mc.find()) return;
      String[] ts = mt.group(1).split(","), cl = mc.group(1).split(",");
      String[] op = null;
      if (opens != null) { Matcher mo = OP.matcher(body); if (mo.find()) op = mo.group(1).split(","); }
      int n = Math.min(ts.length, cl.length);
      for (int i = 0; i < n; i++) {
        String a = ts[i].trim(), b = cl[i].trim();
        if (a.isEmpty() || b.isEmpty() || "null".equals(b)) continue;
        try {
          long sec = Long.parseLong(a);
          long key;
          if (daily) {
            LocalDate dte = Instant.ofEpochSecond(sec).atZone(ET).toLocalDate();
            key = ZonedDateTime.of(dte.getYear(), dte.getMonthValue(), dte.getDayOfMonth(), 16, 0, 0, 0, ET).toInstant().toEpochMilli();
          }
          else key = sec * 1000L + 60_000L;
          out.put(key, Double.parseDouble(b));
          if (op != null && i < op.length) {
            String o = op[i].trim();
            if (!o.isEmpty() && !"null".equals(o)) opens.put(key, Double.parseDouble(o));
          }
        }
        catch (NumberFormatException ignore) {}
      }
    }
    finally {
      c.disconnect();
    }
  }


  // =====================================================================
  //  Levels in NQ points, grouped into stacks
  // =====================================================================
  private double ndxToNq(double k, Settings s)
  {
    if (!Double.isNaN(ndxRatio)) return k * ndxRatio;
    String nsrc = NSRC_AUTO;
    if (NSRC_MANUAL.equals(nsrc)) return k + 100.0;
    return k / Math.max(1, 41.145) * ratio;
  }

  static int intOf(String v, int def) { try { return Integer.parseInt(v.trim()); } catch (Exception e) { return def; } }

  static String presetName(Settings s)
  {
    String p = s.getString(PRESET, P_BEST);
    return P_OPT.equals(p) ? "Options only preset" : P_AMT.equals(p) ? "AMT + options preset" : P_LVL.equals(p) ? "Levels preset" : P_MAIN.equals(p) ? "Main preset" : P_ONVP.equals(p) ? "Overnight + VP preset" : P_FEW.equals(p) ? "Fewest preset" : P_ALL.equals(p) ? "Everything preset" : P_CUSTOM.equals(p) ? "Custom" : "Best preset";
  }

  private volatile double emPct = Double.NaN;      // from Box 1 ("EM 1.23%")
  private volatile double emCentre = Double.NaN, emPts = Double.NaN;
  private volatile boolean emPre = false;          // before 9:30: centred on the current price

  /** Expected-move band for the chart's day: centre = NQ 9:30 open (current price before 9:30). */
  private void updateEm(DataContext ctx, double last)
  {
    Settings s = getSettings();
    double pct = !Double.isNaN(emPct) && emPct > 0 ? emPct : 0.0;
    if (!(pct > 0) || Double.isNaN(last)) { emCentre = Double.NaN; emPts = Double.NaN; return; }
    double c = Double.NaN;
    long asOf = chartTime(ctx);
    if (!ctx.isReplayMode()) asOf = Math.min(asOf, System.currentTimeMillis());
    LocalDate d = Instant.ofEpochMilli(asOf).atZone(ET).toLocalDate();
    long openMs = ZonedDateTime.of(d, java.time.LocalTime.of(9, 30), ET).toInstant().toEpochMilli();
    DataSeries ds = pairingSeries(ctx);
    if (asOf >= openMs && ds != null && ds.size() > 0) {
      int i = barAt(ds, openMs) + 1;
      if (i >= 0 && i < ds.size() && ds.getStartTime(i) >= openMs && ds.getStartTime(i) - openMs <= 30 * 60_000L) c = ds.getOpen(i);
    }
    emPre = Double.isNaN(c);
    if (emPre) c = last;
    emCentre = c; emPts = c * pct / 100.0;
  }

  /** Expected-move filter: drop zones more than 1 EM from the 9:30 open, unless price is close to them. */
  private List<Level> emFilter(List<Level> all, double price, Settings s)
  {
    boolean focus = FOCUS_NDX.equals(pS(s, FOCUS, FOCUS_NDX)), hideIv = pB(s, HIDE_IV1, true);
    if (focus || hideIv) {
      List<Level> f = new ArrayList<>();
      boolean q5 = pB(s, ADD_Q5, true);
      for (Level lv : all) if ((!focus || lv.ndx || (q5 && lv.q5)) && (!hideIv || !lv.ivOnly)) f.add(lv);
      all = f;
    }
    if (!pB(s, EM_ON, true) || Double.isNaN(emPts) || Double.isNaN(emCentre)) return all;
    double near = pD(s, EM_NEAR, 50.0);
    List<Level> out = new ArrayList<>();
    for (Level lv : all)
      if (Math.abs(lv.price - emCentre) <= emPts || (!Double.isNaN(price) && Math.abs(lv.price - price) <= near)) out.add(lv);
    return out;
  }

  // =====================================================================
  //  Overnight + VP levels (tested on 436 days of NQ trades: overnight high / low and the 3- and 7-day
  //  volume profile HVN edges + LVNs beat random levels; 1-day nodes, prior day and delta areas did not).
  //  Built from the chart's 1-minute bars: each bar's volume spread evenly over its range, 2-pt rows.
  //  Globex day = 18:00 -> 17:00 ET. Same node rules as the 'VP Levels - HVN / LVN' TradingView script.
  // =====================================================================
  private volatile String vpKey = "";
  private volatile List<Level> vpCache = new ArrayList<>();
  private volatile String vpStatus = "";

  private static final Map<String, Object[]> VP_SHARED = new java.util.concurrent.ConcurrentHashMap<>();
  private static final Map<String, double[]> VP_ON_SHARED = new java.util.concurrent.ConcurrentHashMap<>();
  private static final java.util.concurrent.atomic.AtomicInteger VP_VER = new java.util.concurrent.atomic.AtomicInteger();

  static LocalDate sessionOf(long t) { return Instant.ofEpochMilli(t).atZone(ET).plusHours(6).toLocalDate(); }

  @SuppressWarnings("unchecked")
  private List<Level> vpLevels(DataContext ctx, Settings s)
  {
    DataSeries ds = pairingSeries(ctx);
    if (ds == null || ds.size() < 100) { vpStatus = "Overnight + VP: no 1-minute data yet"; return new ArrayList<>(); }
    long asOf = chartTime(ctx);
    if (!ctx.isReplayMode()) asOf = Math.min(asOf, System.currentTimeMillis());
    LocalDate cur = sessionOf(asOf - 1);
    boolean night = isNight(ctx, s);
    boolean wOn = !night && pB(s, VP_ON, true), w3 = pB(s, VP_3D, true), w7 = !night && pB(s, VP_7D, true);
    int end = barAt(ds, asOf);
    String key = cur + "|" + (end / 15) + "|" + wOn + w3 + w7 + "|" + ds.size() + "|" + VP_VER.get();
    if (key.equals(vpKey)) return vpCache;
    // walk back: overnight bars of the current session (before 9:30), and 1-min bars of up to 7 earlier sessions
    TreeMap<LocalDate, Map<Integer, Double>> prof = new TreeMap<>();
    TreeMap<LocalDate, Long> firstBar = new TreeMap<>();
    boolean true1m = ds != ctx.getDataSeries() || isOneMinuteChart(ctx), ranOut = true, sawPrev = false;
    double onH = -1e18, onL = 1e18;
    long open930 = ZonedDateTime.of(cur, java.time.LocalTime.of(9, 30), ET).toInstant().toEpochMilli();
    for (int i = Math.max(0, end); i >= 0; i--) {
      long t = ds.getStartTime(i);
      if (t >= asOf) continue;
      LocalDate sd = sessionOf(t);
      if (sd.equals(cur)) {
        long te = ds.getEndTime(i) > 0 ? ds.getEndTime(i) : t + 60_000L;
        if (te <= open930) { onH = Math.max(onH, ds.getHigh(i)); onL = Math.min(onL, ds.getLow(i)); }
        continue;
      }
      sawPrev = true;
      if (!prof.containsKey(sd) && prof.size() >= 8) { ranOut = false; break; }
      firstBar.put(sd, t);
      Map<Integer, Double> m = prof.computeIfAbsent(sd, k -> new HashMap<>());
      double h = ds.getHigh(i), l = ds.getLow(i); double v = ds.getVolume(i);
      if (!(v > 0) || !(h >= l)) continue;
      int k0 = (int) Math.floor(l / 2.0), k1 = (int) Math.floor(h / 2.0);
      double share = v / (k1 - k0 + 1);
      for (int k = k0; k <= k1; k++) m.merge(k, share, Double::sum);
    }
    List<double[]> pts = new ArrayList<>();   // {price}
    List<String> names = new ArrayList<>();
    // the oldest day is only used if the data reaches back to its 18:00 start (a half-loaded day
    // made the 7-day nodes depend on how much history each chart had loaded)
    if (ranOut && !prof.isEmpty()) {
      LocalDate old = prof.firstKey();
      long start = ZonedDateTime.of(old.minusDays(1), java.time.LocalTime.of(18, 0), ET).toInstant().toEpochMilli();
      if (firstBar.get(old) - start > 30 * 60_000L) prof.remove(old);
    }
    List<Map<Integer, Double>> days = new ArrayList<>(prof.descendingMap().values());   // newest first
    String miss = "";
    // shared by every chart: built only from real 1-minute bars, so 1m, 5m, 15m, range... all show the same levels
    if (wOn) {
      long am = asOf / 60_000L;
      double[] sh = VP_ON_SHARED.get(cur.toString());
      if (true1m && sawPrev && onH > -1e17) { if (sh == null || am >= (long) sh[2]) { if (sh == null || sh[0] != onH || sh[1] != onL) VP_VER.incrementAndGet(); VP_ON_SHARED.put(cur.toString(), new double[] {onH, onL, am}); } }
      else if (sh != null) { onH = sh[0]; onL = sh[1]; }
      // else: no chart has full 1-minute data for tonight; keep this chart's own high / low
    }
    if (wOn && onH > -1e17) { pts.add(new double[] {onH}); names.add("ON high"); pts.add(new double[] {onL}); names.add("ON low"); }
    for (int nd : new int[] {3, 7}) {
      if (nd == 3 ? !w3 : !w7) continue;
      String tag = nd + "D", sk = cur + "|" + tag;
      List<double[]> np = new ArrayList<>(); List<String> nn = new ArrayList<>();
      if (true1m && days.size() >= nd) { addNodes(sum(days.subList(0, nd)), tag, np, nn); if (!VP_SHARED.containsKey(sk)) VP_VER.incrementAndGet(); VP_SHARED.put(sk, new Object[] {np, nn}); }
      else if (VP_SHARED.containsKey(sk)) { Object[] o = VP_SHARED.get(sk); np = (List<double[]>) o[0]; nn = (List<String>) o[1]; }
      else if (days.size() >= nd) addNodes(sum(days.subList(0, nd)), tag, np, nn);   // no 1-minute data anywhere: this chart's bars
      else { miss += " · " + tag + " needs " + nd + " full days of 1-min data (" + days.size() + " loaded)"; continue; }
      pts.addAll(np); names.addAll(nn);
    }
    // merge within 5 pts -> stack (+/-5) or single (+/-2.5), like the NYL zones and the test
    Integer[] idx = new Integer[pts.size()];
    for (int i = 0; i < idx.length; i++) idx[i] = i;
    java.util.Arrays.sort(idx, (a, b2) -> Double.compare(pts.get(a)[0], pts.get(b2)[0]));
    List<Level> out = new ArrayList<>();
    int a = 0;
    while (a < idx.length) {
      int b2 = a;
      while (b2 + 1 < idx.length && pts.get(idx[b2 + 1])[0] - pts.get(idx[b2])[0] <= 5.0) b2++;
      double sumP = 0; StringBuilder t = new StringBuilder();
      for (int m = a; m <= b2; m++) { sumP += pts.get(idx[m])[0]; if (t.length() > 0) t.append(" + "); t.append(names.get(idx[m])); }
      int cnt = b2 - a + 1;
      Level lv = new Level(sumP / cnt, 8, cnt, (cnt > 1 ? STAR + cnt + " " : "") + t, cnt > 1);
      out.add(lv);
      a = b2 + 1;
    }
    vpStatus = "Overnight + VP: " + out.size() + " levels" + miss;
    vpKey = key; vpCache = out;
    return out;
  }

  // ---- AMT + options preset (Dec 25 around-the-clock tests, 432 days, vs the same levels moved 15-60 pts) ----
  // Passed in both 2024-25 and 2026: prior day RTH high / low (reclaim), prior week high / low (rejection), VWAP from 18:00
  // (rejection, London). Reaction spots: overnight high / low, prior day POC + value area, VWAP +/-2 sd, 10-day POC / LVN.
  // All built from real 1-minute bars only; volume profile rows are 2 pts (8 ticks). Delta-profile rows are not drawn:
  // the SDK bars carry no bid / ask volume, and an estimated delta is not what was tested.
  private static final Map<String, Object[]> AMT_SHARED = new java.util.concurrent.ConcurrentHashMap<>();   // session -> {sessions loaded, levels, status}
  private volatile String amtStatus = "", amtSession = "", amtKey = null;
  private volatile List<Level> amtCache = new ArrayList<>();
  private volatile long[] vwT = new long[0];
  private volatile double[] vwV = new double[0], vwS = new double[0];
  private volatile double amtOpen = Double.NaN, amtLast = Double.NaN;

  private String amtStretch()
  {
    double em = emPts, o = amtOpen, l = amtLast;
    if (Double.isNaN(em) || !(em > 0)) return "Stretch: needs the expected move from NYL Box 1";
    if (Double.isNaN(o) || Double.isNaN(l)) return "Stretch: starts at the 9:30 open";
    int pct = (int) Math.round(100.0 * Math.abs(l - o) / em);
    return "Stretch: " + pct + "% of the expected move " + (l >= o ? "above" : "below") + " the 9:30 open"
        + (pct >= 75 ? "  ·  stretched: a touch out here is more often the day's high / low" : pct >= 50 ? "  ·  extended" : "");
  }

  static double[] pocVa(Map<Integer, Double> m)
  {
    if (m == null || m.isEmpty()) return null;
    int kmin = java.util.Collections.min(m.keySet()), kmax = java.util.Collections.max(m.keySet()), n = kmax - kmin + 1;
    if (n > 20000) return null;
    double[] v = new double[n]; double tot = 0;
    for (Map.Entry<Integer, Double> e : m.entrySet()) { v[e.getKey() - kmin] = e.getValue(); tot += e.getValue(); }
    int i0 = 0; for (int i = 1; i < n; i++) if (v[i] > v[i0]) i0 = i;
    int lo = i0, hi = i0; double acc = v[i0];
    while (acc < 0.7 * tot) {
      double up = hi + 1 < n ? v[hi + 1] : -1, dn = lo > 0 ? v[lo - 1] : -1;
      if (up < 0 && dn < 0) break;
      if (up >= dn) { hi++; acc += up; } else { lo--; acc += dn; }
    }
    return new double[] {(kmin + i0) * 2.0 + 1.0, (kmin + hi) * 2.0 + 2.0, (kmin + lo) * 2.0};
  }

  private List<Level> amtLevels(DataContext ctx)
  {
    DataSeries ds = pairingSeries(ctx);
    if (ds == null || ds.size() < 200) { amtStatus = "AMT: no 1-minute data yet"; return new ArrayList<>(); }
    long asOf = chartTime(ctx);
    if (!ctx.isReplayMode()) asOf = Math.min(asOf, System.currentTimeMillis());
    boolean true1m = ds != ctx.getDataSeries() || isOneMinuteChart(ctx);
    LocalDate cur = sessionOf(asOf - 1);
    int end = barAt(ds, asOf);
    ZonedDateTime zn = Instant.ofEpochMilli(asOf).atZone(ET);
    int mNow = zn.getHour() * 60 + zn.getMinute();
    amtSession = mNow >= 18 * 60 || mNow < 2 * 60 ? "Asia: breaks tend to keep going - break-and-go at prior day high / low; fades are weakest"
        : mNow < 8 * 60 ? "London: best session for fades - reclaim at prior day high / low, rejection at prior week high / low and VWAP"
        : mNow < 9 * 60 + 30 ? "NY pre-market: rejections tested worst here - wait for the open"
        : mNow < 12 * 60 ? "NY morning: rejection at prior week high / low; reclaim at prior day high / low"
        : mNow < 16 * 60 ? "NY afternoon: reclaim at prior day VAH / VAL; reactions at prior day POC and VWAP +/-2 sd"
        : "After 4 pm: not tested";
    String key = cur + "|" + end + "|" + ds.size() + "|" + true1m;
    if (key.equals(amtKey)) return amtCache;
    if (!true1m) {
      Object[] sh = AMT_SHARED.get(cur.toString());
      if (sh == null) { amtStatus = "AMT: waiting for 1-minute data (MotiveWave is still loading it, or open a 1-minute chart)"; return new ArrayList<>(); }
      @SuppressWarnings("unchecked") List<Level> got = (List<Level>) sh[1];
      amtStatus = (String) sh[2] + " · shared from the 1-minute chart"; amtKey = key; amtCache = got; return got;
    }
    long open930 = ZonedDateTime.of(cur, java.time.LocalTime.of(9, 30), ET).toInstant().toEpochMilli();
    TreeMap<LocalDate, Map<Integer, Double>> rthProf = new TreeMap<>(), fullProf = new TreeMap<>();
    TreeMap<LocalDate, double[]> hl = new TreeMap<>();       // {rthHi, rthLo, fullHi, fullLo, onHi, onLo}
    TreeMap<LocalDate, Long> firstBar = new TreeMap<>();
    List<double[]> vw = new ArrayList<>();                   // {t, tp, vol} of the current session, newest first
    double onH = -1e18, onL = 1e18, o930 = Double.NaN, lastC = Double.NaN;
    for (int i = Math.max(0, end); i >= 0; i--) {
      long t = ds.getStartTime(i);
      if (t >= asOf) continue;
      LocalDate sd = sessionOf(t);
      double h = ds.getHigh(i), l = ds.getLow(i), c = ds.getClose(i), v = ds.getVolume(i);
      if (!(h >= l)) continue;
      if (sd.equals(cur)) {
        if (Double.isNaN(lastC)) lastC = c;
        vw.add(new double[] {t, (h + l + c) / 3.0, v > 0 ? v : 1});
        long te = ds.getEndTime(i) > 0 ? ds.getEndTime(i) : t + 60_000L;
        if (te <= open930) { onH = Math.max(onH, h); onL = Math.min(onL, l); }
        if (t >= open930) o930 = ds.getOpen(i);              // walking backwards: ends on the first bar at / after 9:30
        continue;
      }
      if (!hl.containsKey(sd) && hl.size() >= 13) break;
      firstBar.put(sd, t);
      double[] x = hl.computeIfAbsent(sd, k -> new double[] {-1e18, 1e18, -1e18, 1e18, -1e18, 1e18});
      x[2] = Math.max(x[2], h); x[3] = Math.min(x[3], l);
      ZonedDateTime z = Instant.ofEpochMilli(t).atZone(ET); int m = z.getHour() * 60 + z.getMinute();
      boolean rth = m >= 9 * 60 + 30 && m < 16 * 60 && z.toLocalDate().equals(sd);
      if (rth) { x[0] = Math.max(x[0], h); x[1] = Math.min(x[1], l); }
      else if (!z.toLocalDate().equals(sd) || m < 9 * 60 + 30) { x[4] = Math.max(x[4], h); x[5] = Math.min(x[5], l); }
      if (!(v > 0)) continue;
      int k0 = (int) Math.floor(l / 2.0), k1 = (int) Math.floor(h / 2.0); double share = v / (k1 - k0 + 1);
      Map<Integer, Double> fm_ = fullProf.computeIfAbsent(sd, k -> new HashMap<>());
      for (int k = k0; k <= k1; k++) fm_.merge(k, share, Double::sum);
      if (rth) { Map<Integer, Double> rm = rthProf.computeIfAbsent(sd, k -> new HashMap<>()); for (int k = k0; k <= k1; k++) rm.merge(k, share, Double::sum); }
    }
    // VWAP from the 18:00 open of this session, with volume-weighted standard deviation
    int nv = vw.size(); long[] T = new long[nv]; double[] V1 = new double[nv], S1 = new double[nv];
    double cw = 0, cp = 0, cpp = 0;
    for (int j = 0; j < nv; j++) {
      double[] e = vw.get(nv - 1 - j); cw += e[2]; cp += e[2] * e[1]; cpp += e[2] * e[1] * e[1];
      T[j] = (long) e[0]; V1[j] = cp / cw; S1[j] = Math.sqrt(Math.max(0, cpp / cw - V1[j] * V1[j]));
    }
    vwT = T; vwV = V1; vwS = S1; amtOpen = asOf >= open930 ? o930 : Double.NaN; amtLast = lastC;
    // a half-loaded oldest session is dropped (its profile / high-low would depend on how much history loaded)
    if (!hl.isEmpty()) {
      LocalDate old = hl.firstKey();
      long start = ZonedDateTime.of(old.minusDays(1), java.time.LocalTime.of(18, 0), ET).toInstant().toEpochMilli();
      if (old.getDayOfWeek() == java.time.DayOfWeek.MONDAY) start = ZonedDateTime.of(old.minusDays(1), java.time.LocalTime.of(18, 0), ET).toInstant().toEpochMilli();
      if (firstBar.get(old) - start > 30 * 60_000L) { hl.remove(old); rthProf.remove(old); fullProf.remove(old); }
    }
    List<double[]> pts = new ArrayList<>(); List<String> names = new ArrayList<>();
    String miss = "";
    LocalDate pd = null;
    for (LocalDate d2 : hl.descendingKeySet()) if (hl.get(d2)[0] > -1e17) { pd = d2; break; }
    if (pd != null) {
      double[] x = hl.get(pd);
      pts.add(new double[] {x[0]}); names.add("PDH"); pts.add(new double[] {x[1]}); names.add("PDL");
      double[] pv = pocVa(rthProf.get(pd));
      if (pv != null) { pts.add(new double[] {pv[0]}); names.add("pd POC"); pts.add(new double[] {pv[1]}); names.add("pd VAH"); pts.add(new double[] {pv[2]}); names.add("pd VAL"); }
    } else miss += " · no prior day yet";
    // overnight high / low: today's from 9:30; before 9:30 yesterday's (today's is still forming)
    if (asOf >= open930 && onH > -1e17) { pts.add(new double[] {onH}); names.add("ON high"); pts.add(new double[] {onL}); names.add("ON low"); }
    else if (asOf < open930 && pd != null && hl.get(pd)[4] > -1e17) { pts.add(new double[] {hl.get(pd)[4]}); names.add("yest ON high"); pts.add(new double[] {hl.get(pd)[5]}); names.add("yest ON low"); }
    // prior week high / low (full sessions of the calendar week before this one); needs that whole week loaded
    java.time.temporal.WeekFields wf = java.time.temporal.WeekFields.ISO;
    LocalDate pwDay = cur.minusDays(7); int wk = pwDay.get(wf.weekOfWeekBasedYear()), wy = pwDay.get(wf.weekBasedYear());
    LocalDate pwMon = pwDay.with(java.time.DayOfWeek.MONDAY);
    double wH = -1e18, wL = 1e18; int wn = 0;
    for (Map.Entry<LocalDate, double[]> e : hl.entrySet()) {
      LocalDate d2 = e.getKey();
      if (d2.get(wf.weekOfWeekBasedYear()) == wk && d2.get(wf.weekBasedYear()) == wy) { wH = Math.max(wH, e.getValue()[2]); wL = Math.min(wL, e.getValue()[3]); wn++; }
    }
    boolean wkFull = wn > 0 && !hl.isEmpty() && !hl.firstKey().isAfter(pwMon.plusDays(1));
    if (wkFull) { pts.add(new double[] {wH}); names.add("PWH"); pts.add(new double[] {wL}); names.add("PWL"); }
    else miss += " · prior week high / low needs more 1-min history (" + hl.size() + " days loaded)";
    // 10-day composite (full sessions): POC + low-volume nodes
    List<Map<Integer, Double>> days = new ArrayList<>();
    for (LocalDate d2 : fullProf.descendingKeySet()) if (hl.containsKey(d2)) days.add(fullProf.get(d2));
    if (days.size() >= 10) {
      Map<Integer, Double> comp = sum(days.subList(0, 10));
      double[] pv = pocVa(comp);
      if (pv != null) { pts.add(new double[] {pv[0]}); names.add("10D POC"); }
      List<double[]> np = new ArrayList<>(); List<String> nn = new ArrayList<>();
      addNodes(comp, "10D", np, nn);
      for (int i = 0; i < np.size(); i++) if (nn.get(i).contains("LVN")) { pts.add(np.get(i)); names.add(nn.get(i)); }
    } else miss += " · 10-day POC / LVN needs 10 full days (" + days.size() + " loaded)";
    Integer[] idx = new Integer[pts.size()];
    for (int i = 0; i < idx.length; i++) idx[i] = i;
    java.util.Arrays.sort(idx, (a, b2) -> Double.compare(pts.get(a)[0], pts.get(b2)[0]));
    List<Level> out = new ArrayList<>();
    for (int i = 0; i < idx.length; i++) {
      double pr = pts.get(idx[i])[0]; String nm = names.get(idx[i]);
      Level prev = out.isEmpty() ? null : out.get(out.size() - 1);
      if (prev != null && pr - prev.price <= 1.0) { out.set(out.size() - 1, new Level(prev.price, 10, 1, prev.text + " + " + nm, false)); continue; }
      out.add(new Level(pr, 10, 1, nm, false));
    }
    amtStatus = "AMT: " + out.size() + " levels" + (pd != null ? " (prior day " + pd + ")" : "") + " + VWAP from 18:00" + miss;
    Object[] sh = AMT_SHARED.get(cur.toString());
    if (sh == null || (int) sh[0] <= hl.size()) AMT_SHARED.put(cur.toString(), new Object[] {hl.size(), out, amtStatus});
    else { @SuppressWarnings("unchecked") List<Level> got = (List<Level>) sh[1]; out = got; amtStatus = (String) sh[2] + " · shared from the chart with the most 1-min data"; }
    amtKey = key; amtCache = out;
    return out;
  }

  /** VWAP from the 18:00 open (solid) with +/-1 sd (faint) and +/-2 sd (dashed) bands. */
  private void drawVwap(Graphics2D g, DrawContext dc, Settings s)
  {
    long[] T = vwT; double[] V1 = vwV, S1 = vwS;
    if (T.length < 2 || V1.length != T.length || S1.length != T.length) return;
    Rectangle b = dc.getBounds();
    Color c = s.getColor(LVL_COLOR) != null ? s.getColor(LVL_COLOR) : new Color(232, 176, 75);
    Stroke old = g.getStroke(); java.awt.Shape clip = g.getClip();
    g.setClip(b);
    double[] ks = {0, 1, -1, 2, -2};
    for (double k : ks) {
      java.awt.geom.Path2D.Double path = new java.awt.geom.Path2D.Double(); boolean started = false;
      for (int j = (k == 0 ? 0 : Math.min(60, T.length - 1)); j < T.length; j++) {
        int x = dc.translateTime(T[j]);
        if (x < b.x - 50 || x > b.x + b.width + 50) { continue; }
        int y = dc.translateValue(V1[j] + k * S1[j]);
        if (!started) { path.moveTo(x, y); started = true; } else path.lineTo(x, y);
      }
      if (!started) continue;
      g.setColor(withFade(c, k == 0 ? 0 : Math.abs(k) == 1 ? 55 : 25));
      g.setStroke(k == 0 ? new BasicStroke(1.6f) : Math.abs(k) == 2 ? new BasicStroke(1.1f, BasicStroke.CAP_BUTT, BasicStroke.JOIN_MITER, 10f, new float[] {5f, 4f}, 0f) : new BasicStroke(1f));
      g.draw(path);
    }
    FontMetrics fm = g.getFontMetrics(); int j = T.length - 1; int x = Math.min(b.x + b.width - 60, dc.translateTime(T[j]) + 4);
    g.setColor(c);
    g.drawString("VWAP", x, dc.translateValue(V1[j]) - 2);
    g.drawString("+2 sd", x, dc.translateValue(V1[j] + 2 * S1[j]) - 2);
    g.drawString("-2 sd", x, dc.translateValue(V1[j] - 2 * S1[j]) + fm.getAscent());
    g.setStroke(old); g.setClip(clip);
  }

  // ---- Levels preset (Dec 24 tests on NQ: the only level types that beat random lines) ----
  // Liquidity = 1-minute swing highs / lows (12 bars each side, same rule as the Order Blocks + Liquidity study)
  // that price has not taken out yet; best traded as a reclaim (close through, then close back). Frozen at 9:30
  // for the session like in the test (before 9:30 they update as swings form / get taken). Plus prior RTH high / low.
  private volatile String lvlStatus = "", lvlKey = null;
  private static final Map<String, Object[]> LIQ_SHARED = new java.util.concurrent.ConcurrentHashMap<>();   // day -> {cut minute, bars used, levels, status}
  private static final java.util.concurrent.atomic.AtomicInteger LIQ_VER = new java.util.concurrent.atomic.AtomicInteger();
  private volatile List<Level> lvlCache = new ArrayList<>();
  private List<Level> liqLevels(DataContext ctx)
  {
    DataSeries ds = pairingSeries(ctx);
    if (ds == null || ds.size() < 200) { lvlStatus = "Levels: no 1-minute data yet"; return new ArrayList<>(); }
    long asOf = chartTime(ctx);
    if (!ctx.isReplayMode()) asOf = Math.min(asOf, System.currentTimeMillis());
    LocalDate d = Instant.ofEpochMilli(asOf).atZone(ET).toLocalDate();
    long t930 = ZonedDateTime.of(d, java.time.LocalTime.of(9, 30), ET).toInstant().toEpochMilli();
    long cut = asOf < t930 ? asOf : t930;
    int n = ds.size() - 1;
    while (n > 0 && (ds.getEndTime(n) > 0 ? ds.getEndTime(n) : ds.getStartTime(n) + 60_000L) > cut) n--;
    // Same levels on every chart: built only from real 1-minute bars (1m chart, or the 1-minute series behind a
    // 5m / 15m / range chart) and shared between charts; the chart with the most 1-minute history wins.
    boolean true1m = ds != ctx.getDataSeries() || isOneMinuteChart(ctx);
    long cutMin = cut / 60_000L;
    String day = d.toString();
    Object[] sh = LIQ_SHARED.get(day);
    String key = d + "|" + n + "|" + ds.size() + "|" + LIQ_VER.get() + "|" + true1m;
    if (key.equals(lvlKey)) return lvlCache;
    if (!true1m || (sh != null && (long) sh[0] == cutMin && (int) sh[1] > n + 1)) {
      if (sh != null && ((long) sh[0] == cutMin || !true1m)) {
        @SuppressWarnings("unchecked") List<Level> got = (List<Level>) sh[2];
        lvlStatus = (String) sh[3] + " · shared from the chart with the most 1-min data";
        lvlKey = key; lvlCache = got; return got;
      }
      if (!true1m) { lvlStatus = "Levels: waiting for 1-minute data (MotiveWave is still loading it, or open a 1-minute chart)"; return new ArrayList<>(); }
    }
    final int L = 12;
    double ref = ds.getClose(n);
    double[] maxAfter = new double[n + 2], minAfter = new double[n + 2];
    maxAfter[n + 1] = -1e18; minAfter[n + 1] = 1e18;
    for (int j = n; j >= 0; j--) { maxAfter[j] = Math.max(maxAfter[j + 1], ds.getHigh(j)); minAfter[j] = Math.min(minAfter[j + 1], ds.getLow(j)); }
    List<double[]> pts = new ArrayList<>(); List<String> names = new ArrayList<>();
    for (int p = L; p + L <= n; p++) {
      double hp = ds.getHigh(p), lp = ds.getLow(p);
      boolean ph = true, pl = true;
      for (int k = 1; k <= L && (ph || pl); k++) {
        if (ds.getHigh(p - k) > hp || ds.getHigh(p + k) >= hp) ph = false;
        if (ds.getLow(p - k) < lp || ds.getLow(p + k) <= lp) pl = false;
      }
      // not taken out after the swing was confirmed (bar p + L), up to the cut-off
      if (ph && maxAfter[Math.min(n + 1, p + L + 1)] <= hp && Math.abs(hp - ref) <= 400) { pts.add(new double[] {hp}); names.add("LIQ H"); }
      if (pl && minAfter[Math.min(n + 1, p + L + 1)] >= lp && Math.abs(lp - ref) <= 400) { pts.add(new double[] {lp}); names.add("LIQ L"); }
    }
    // prior RTH session high / low (9:30-16:00 ET of the last weekday session before today)
    double ph = -1e18, pl = 1e18; LocalDate pd = null;
    for (int j = n; j >= 0; j--) {
      ZonedDateTime z = Instant.ofEpochMilli(ds.getStartTime(j)).atZone(ET);
      LocalDate jd = z.toLocalDate(); int m = z.getHour() * 60 + z.getMinute();
      if (!jd.isBefore(d)) continue;
      if (m < 9 * 60 + 30 || m >= 16 * 60) continue;
      if (pd == null) pd = jd;
      if (!jd.equals(pd)) break;
      ph = Math.max(ph, ds.getHigh(j)); pl = Math.min(pl, ds.getLow(j));
    }
    if (pd != null) { pts.add(new double[] {ph}); names.add("PDH"); pts.add(new double[] {pl}); names.add("PDL"); }
    // drop exact repeats (within 1 pt), keep everything else as single zones
    Integer[] idx = new Integer[pts.size()];
    for (int i = 0; i < idx.length; i++) idx[i] = i;
    java.util.Arrays.sort(idx, (a, b2) -> Double.compare(pts.get(a)[0], pts.get(b2)[0]));
    List<Level> out = new ArrayList<>();
    for (int i = 0; i < idx.length; i++) {
      double pr = pts.get(idx[i])[0]; String nm = names.get(idx[i]);
      Level prev = out.isEmpty() ? null : out.get(out.size() - 1);
      if (prev != null && pr - prev.price <= 1.0) {
        if (nm.startsWith("PD") && !prev.text.contains(nm)) out.set(out.size() - 1, new Level(prev.price, 10, 1, prev.text + " + " + nm, false));
        continue;
      }
      out.add(new Level(pr, 10, 1, nm, false));
    }
    int nl = 0; for (Level lv : out) if (lv.text.contains("LIQ")) nl++;
    lvlStatus = "Levels: " + nl + " liquidity" + (pd != null ? " + prior day high / low (" + pd + ")" : "") + (asOf < t930 ? " · live until 9:30" : " · frozen at 9:30");
    Object[] cur = LIQ_SHARED.get(day);
    if (cur == null || (long) cur[0] < cutMin || ((long) cur[0] == cutMin && (int) cur[1] < n + 1)) {
      LIQ_SHARED.put(day, new Object[] {cutMin, n + 1, out, lvlStatus}); LIQ_VER.incrementAndGet();
    }
    lvlKey = d + "|" + n + "|" + ds.size() + "|" + LIQ_VER.get() + "|" + true1m; lvlCache = out;
    return out;
  }

  static Map<Integer, Double> sum(List<Map<Integer, Double>> ms)
  {
    Map<Integer, Double> r = new HashMap<>();
    for (Map<Integer, Double> m : ms) for (Map.Entry<Integer, Double> e : m.entrySet()) r.merge(e.getKey(), e.getValue(), Double::sum);
    return r;
  }

  /** HVN edges (where a high-volume shelf ends) + LVNs; Pine defaults: smoothing 2, window 6, 2 + 2, 40% / 30%, edge 55%. */
  static void addNodes(Map<Integer, Double> m, String tag, List<double[]> pts, List<String> names)
  {
    if (m.isEmpty()) return;
    int kmin = java.util.Collections.min(m.keySet()), kmax = java.util.Collections.max(m.keySet()), n = kmax - kmin + 1;
    if (n > 20000) return;
    double[] raw = new double[n];
    for (Map.Entry<Integer, Double> e : m.entrySet()) raw[e.getKey() - kmin] = e.getValue();
    double[] sm = new double[n];
    for (int i = 0; i < n; i++) { double ss = 0; int c = 0; for (int j = Math.max(0, i - 2); j <= Math.min(n - 1, i + 2); j++) { ss += raw[j]; c++; } sm[i] = ss / c; }
    double poc = 0; for (double x : sm) poc = Math.max(poc, x);
    double[] pre = new double[n], suf = new double[n];
    double run = 0; for (int i = 0; i < n; i++) { run = Math.max(run, sm[i]); pre[i] = run; }
    run = 0; for (int i = n - 1; i >= 0; i--) { run = Math.max(run, sm[i]); suf[i] = run; }
    List<Integer> hI = new ArrayList<>(), lI = new ArrayList<>();
    final int W = 6;
    for (int i = 0; i < n; i++) {
      boolean isMax = true, isMin = true;
      for (int j = Math.max(0, i - W); j <= Math.min(n - 1, i + W); j++) {
        if (j == i) continue;
        if (sm[j] > sm[i] || (sm[j] == sm[i] && j < i)) isMax = false;
        if (sm[j] < sm[i] || (sm[j] == sm[i] && j < i)) isMin = false;
      }
      if (isMax && sm[i] >= poc * 0.40) hI.add(i);
      boolean inside = i - W >= 0 && i + W <= n - 1 && pre[i] >= poc * 0.40 && suf[i] >= poc * 0.40;
      if (isMin && inside && sm[i] <= poc * 0.30) lI.add(i);
    }
    hI.sort((x, y) -> Double.compare(sm[y], sm[x]));
    lI.sort((x, y) -> Double.compare(sm[x], sm[y]));
    for (int t = 0; t < Math.min(2, hI.size()); t++) {
      int pk = hI.get(t); double thr = sm[pk] * 0.55; int up = pk, dn = pk;
      while (up + 1 <= n - 1 && sm[up + 1] >= thr) up++;
      while (dn - 1 >= 0 && sm[dn - 1] >= thr) dn--;
      pts.add(new double[] {(kmin + up + 1) * 2.0}); names.add(tag + " HVN top");
      pts.add(new double[] {(kmin + dn) * 2.0}); names.add(tag + " HVN bottom");
    }
    for (int t = 0; t < Math.min(2, lI.size()); t++) { pts.add(new double[] {(kmin + lI.get(t)) * 2.0 + 1.0}); names.add(tag + " LVN"); }
  }

  /** "Less noise": keep only the N stacks and M singles nearest to price, above and below. */
  private static List<Level> nearest(List<Level> all, double price, Settings s)
  {
    if (!pB(s, NEAR_ON, true) || Double.isNaN(price)) return all;
    int ns = pI(s, NEAR_STACKS, 3), ng = pI(s, NEAR_SINGLES, 3);
    List<Level> out = new ArrayList<>();
    for (boolean stack : new boolean[] {true, false}) {
      int n = stack ? ns : ng;
      List<Level> up = new ArrayList<>(), dn = new ArrayList<>();
      for (Level lv : all) if (lv.stack == stack) (lv.price >= price ? up : dn).add(lv);
      up.sort((a, b) -> Double.compare(a.price, b.price));
      dn.sort((a, b) -> Double.compare(b.price, a.price));
      out.addAll(up.subList(0, Math.min(n, up.size())));
      out.addAll(dn.subList(0, Math.min(n, dn.size())));
    }
    out.sort((a, b) -> Double.compare(a.price, b.price));
    return out;
  }

  private List<Level> levels(Instrument ins, Settings s)
  {
    List<Level> out = new ArrayList<>();
    if (Double.isNaN(ratio)) return out;
    int nylLayer = intOf(pS(s, NYL_LAYER, "12"), 12), ivLayer = intOf(pS(s, IV_LAYER, "12"), 12);
    int ivMin = pI(s, IV_MIN, 0), minStack = Math.max(2, pI(s, MIN_STACK, 2));
    double tol = pD(s, STACK_PTS, 5.0);
    boolean singles = pB(s, SINGLE_ON, true);

    List<Item> items = new ArrayList<>();
    for (Nyl n : nyl) {
      if (!n.ndx && n.layer > nylLayer) continue;
      items.add(new Item(round(n.ndx ? ndxToNq(n.k, s) : n.k * ratio, ins, s), n.k, n.ndx ? 1 : 0, 0, 0));
    }
    for (Ivw w : ivw) {
      if (w.layer > ivLayer || w.score < ivMin) continue;
      items.add(new Item(round(w.ndx ? ndxToNq(w.k, s) : w.k * ratio, ins, s), w.k, w.ndx ? 3 : 2, w.side, w.score));
    }
    items.sort((a, b) -> Double.compare(a.price, b.price));
    int n = items.size(), a = 0;
    while (a < n) {
      int b = a;
      while (b + 1 < n && items.get(b + 1).price - items.get(b).price <= tol) b++;
      int cnt = b - a + 1;
      if (cnt >= minStack) {
        StringBuilder tq = new StringBuilder(), tn = new StringBuilder(), tw = new StringBuilder();
        double yQ = Double.NaN, yN = Double.NaN, yI = Double.NaN;
        int best = -1, side = 9;
        for (int m = a; m <= b; m++) {
          Item it = items.get(m);
          if (it.type == 0) { yQ = it.price; tq.append(tq.length() > 0 ? "/" : "").append(fmtStrike(it.k)); }
          else if (it.type == 1) { yN = it.price; tn.append(tn.length() > 0 ? "/" : "").append(fmtStrike(it.k)); }
          else {
            tw.append(tw.length() > 0 ? " · " : "").append("IVW ").append(it.type == 3 ? "NDX " : "").append(fmtStrike(it.k))
              .append(' ').append(it.side == 1 ? "S" : it.side == -1 ? "R" : "M").append(it.score);
            if (it.score > best) { best = it.score; side = it.side; yI = it.price; }
          }
        }
        StringBuilder t = new StringBuilder(STAR).append(cnt);
        if (tq.length() > 0) t.append(" NYL ").append(tq);
        if (tn.length() > 0) t.append(tq.length() > 0 ? " · " : " ").append("NDX ").append(tn);
        if (tw.length() > 0) t.append(" · ").append(tw);
        // NDX-led mode: centre the zone on the NDX strike (2-year test: slightly better than the QQQ one)
        boolean ndxC = FOCUS_NDX.equals(pS(s, FOCUS, FOCUS_NDX)) && !Double.isNaN(yN);
        double y = ndxC ? yN : !Double.isNaN(yQ) ? yQ : !Double.isNaN(yN) ? yN : yI;
        Level lv = new Level(y, side, cnt, t.toString(), true);
        lv.ndx = tn.length() > 0; lv.ivOnly = tq.length() == 0 && tn.length() == 0;
        out.add(lv);
      }
      else if (singles) {
        for (int m = a; m <= b; m++) {
          Item it = items.get(m);
          String t = it.type == 0 ? "NYL " + fmtStrike(it.k) : it.type == 1 ? "NDX " + fmtStrike(it.k)
              : "IVW " + (it.type == 3 ? "NDX " : "") + fmtStrike(it.k) + " " + (it.side == 1 ? "S" : it.side == -1 ? "R" : "M") + it.score;
          Level lv = new Level(it.price, it.type <= 1 ? 9 : it.side, 1, t, false);
          lv.ndx = it.type == 1; lv.ivOnly = it.type >= 2;
          if (it.type == 0) for (Nyl q : nyl) if (!q.ndx && q.k == it.k) { lv.q5 = q.layer <= 5; break; }
          out.add(lv);
        }
      }
      a = b + 1;
    }
    return out;
  }

  private static double round(double v, Instrument ins, Settings s)
  {
    return true && ins != null ? ins.round(v) : v;
  }

  // =====================================================================
  //  Alerts: once when price first tags a stack
  // =====================================================================
  private void checkTouches(DataContext ctx)
  {
    if (ctx.isLoadingData() || Double.isNaN(ratio)) return;
    if (isNight(ctx, getSettings())) return;
    DataSeries ds = ctx.getDataSeries();
    int i = ds.size() - 1;
    if (i < 1) return;
    Settings s = getSettings();
    Instrument ins = ctx.getInstrument();
    boolean zone = "ZONE".equals(s.getString(DRAW_AS, "ZONE"));
    double half = zone ? s.getDouble(ZONE, 5.0) : 0;
    updateEm(ctx, ds.getClose(i - 1));
    for (Level lv : nearest(emFilter(levels(ins, s), ds.getClose(i - 1), s), ds.getClose(i - 1), s)) {
      if (!lv.stack) continue;
      double top = lv.price + half, bot = lv.price - half;
      boolean now = ds.getHigh(i) >= bot && ds.getLow(i) <= top;
      boolean prev = ds.getHigh(i - 1) >= bot && ds.getLow(i - 1) <= top;
      String id = lv.text;
      Integer last = lastSignalBar.get(id);
      if (now && !prev && (last == null || last != i)) {
        lastSignalBar.put(id, i);
        ctx.signal(i, Signals.STACK_TOUCH, (ins == null ? "NQ" : ins.getSymbol()) + " tagged stack " + lv.text + " @ " + fmtPrice(lv.price, ins), lv.price);
      }
    }
  }


  // =====================================================================
  //  Helpers
  // =====================================================================
  static String fmtStrike(double k)
  {
    return k == Math.rint(k) ? String.valueOf((long) k) : String.valueOf(k);
  }

  static String fmtPrice(double v, Instrument ins)
  {
    return ins != null ? ins.format(v) : String.format("%.2f", v);
  }

  private static Stroke strokeOf(PathInfo p, float[] dash)
  {
    if (p != null && p.getStroke() != null) return p.getStroke();
    return new BasicStroke(1f, BasicStroke.CAP_BUTT, BasicStroke.JOIN_MITER, 10f, dash, 0f);
  }


  // =====================================================================
  //  Drawing
  // =====================================================================
  static Color withFade(Color c, int fade)
  {
    int a = (int) Math.round(c.getAlpha() * (100 - Math.max(0, Math.min(90, fade))) / 100.0);
    return new Color(c.getRed(), c.getGreen(), c.getBlue(), a);
  }

  /** Options Flow divergences on the candles: green up-triangle under the bar (long), orange down-triangle above (short). */
  private void drawFlowMarks(Graphics2D g, DrawContext dc, DataSeries ds, FontMetrics fm)
  {
    Rectangle b = dc.getBounds();
    Color up = new Color(29, 158, 117), dn = new Color(216, 90, 48);
    Object aa = g.getRenderingHint(RenderingHints.KEY_ANTIALIASING);
    g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
    for (long[] m : flowMarks) {
      int idx = ds.findIndex(m[0]);
      if (idx < 0 || idx >= ds.size()) continue;
      int x = dc.translateTime(ds.getStartTime(idx) + (ds.getEndTime(idx) - ds.getStartTime(idx)) / 2);
      if (x < b.x || x > b.x + b.width) continue;
      boolean lng = m[1] > 0;
      int y = lng ? dc.translateValue(ds.getLow(idx)) + 5 : dc.translateValue(ds.getHigh(idx)) - 5;
      int base = lng ? y + 10 : y - 10;
      g.setColor(lng ? up : dn);
      g.fillPolygon(new int[] {x, x - 6, x + 6}, new int[] {y, base, base}, 3);
      String t = "DIV";
      g.drawString(t, x - fm.stringWidth(t) / 2, lng ? base + fm.getAscent() + 1 : base - 3);
    }
    g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, aa);
  }

  class StackFigure extends Figure
  {
    @Override public boolean isVisible(DrawContext dc) { return true; }
    @Override public boolean contains(double x, double y, DrawContext dc) { return false; }

    @Override
    public void draw(Graphics2D g, DrawContext dc)
    {
      try { drawInner(g, dc); }
      catch (Throwable t) { report("draw", t); }
      if (!lastError.isEmpty()) {
        Rectangle b = dc.getBounds();
        g.setFont(new Font("SansSerif", Font.PLAIN, 11));
        g.setColor(new Color(239, 68, 68));
        String e = "Stacked->NQ error: " + lastError;
        g.drawString(e, b.x + b.width - g.getFontMetrics().stringWidth(e) - 8, b.y + b.height - 8);
      }
    }

    private void drawInner(Graphics2D g, DrawContext dc)
    {
      Settings s = getSettings();
      Rectangle b = dc.getBounds();
      DataContext ctx = dc.getDataContext();
      DataSeries ds = ctx.getDataSeries();
      Instrument ins = ctx.getInstrument();
      updateRatios(ctx);
      double r = ratio;

      g.setRenderingHint(RenderingHints.KEY_TEXT_ANTIALIASING, RenderingHints.VALUE_TEXT_ANTIALIAS_ON);
      Font font = s.getFont(FONT) != null && s.getFont(FONT).getFont() != null ? s.getFont(FONT).getFont() : new Font("SansSerif", Font.PLAIN, 11);
      g.setFont(font);
      FontMetrics fm = g.getFontMetrics();
      Color bg = dc.getDefaults() != null ? dc.getDefaults().getBackgroundColor() : null;
      Color numColor = readable(s.getColor(LADDER_COLOR) != null ? s.getColor(LADDER_COLOR) : Color.GRAY, bg);
      boolean hasData = ds != null && ds.size() > 0;
      double last = hasData ? ds.getClose(ds.size() - 1) : Double.NaN;

      updateEm(ctx, last);
      boolean night = isNight(ctx, s);
      boolean lvlMode = P_LVL.equals(s.getString(PRESET, P_BEST));
      boolean onvp = P_ONVP.equals(s.getString(PRESET, P_BEST)) || night || lvlMode;
      List<Level> lvls = onvp ? new ArrayList<>() : new ArrayList<>(nearest(emFilter(levels(ins, s), last, s), last, s));
      boolean amtMode = P_AMT.equals(s.getString(PRESET, P_BEST));
      if (amtMode && Double.isNaN(r)) lvls.clear();
      if (amtMode) lvls.addAll(amtLevels(ctx));
      if (lvlMode) lvls.addAll(liqLevels(ctx));
      else if (onvp || pB(s, ONVP_ADD, false)) lvls.addAll(vpLevels(ctx, s));
      if (s.getBoolean(SHOW_INFO, true)) {
        long stacks = lvls.stream().filter(l -> l.stack).count();
        String info = Double.isNaN(r) ? "Stacked->NQ: no ratio yet"
            : "Stacked  ·  NQ/" + etfName + " " + String.format("%.3f", r) + "  ·  " + ratioInfo
              + "  ·  " + stacks + " stacks from " + nyl.size() + " NYL + " + ivw.size() + " IV walls"
              + "  ·  " + presetName(s) + (night ? " · night (6pm-8am): 3-day nodes only" : "")
              + (Double.isNaN(emPts) ? (pB(s, EM_ON, true) ? "  ·  no EM in Box 1" : "")
                 : "  ·  EM ±" + Math.round(emPts) + (emPre ? " (pre-market)" : "") + (pB(s, EM_ON, true) ? "" : " (filter off)"));
        g.setColor(numColor);
        int y0 = b.y + fm.getAscent() + 6;
        g.drawString(info, b.x + b.width - fm.stringWidth(info) - 8, y0);
        if (!nylStatus.isEmpty()) {
          String ns = nylStatus;
          if (nylMod > 0 && ns.startsWith("NYL auto") && System.currentTimeMillis() - nylMod > 20 * 60_000L)
            ns = ns + "  ·  NYL Sync not running? list file from " + NYL_FMT.format(Instant.ofEpochMilli(nylMod));
          y0 += fm.getHeight();
          g.drawString(ns, b.x + b.width - fm.stringWidth(ns) - 8, y0);
        }
        if (amtMode) {
          for (String ln : new String[] {amtStatus, amtStretch(), amtSession}) {
            if (ln == null || ln.isEmpty()) continue;
            y0 += fm.getHeight();
            g.drawString(ln, b.x + b.width - fm.stringWidth(ln) - 8, y0);
          }
        }
        else if (lvlMode && !lvlStatus.isEmpty()) {
          y0 += fm.getHeight();
          g.drawString(lvlStatus, b.x + b.width - fm.stringWidth(lvlStatus) - 8, y0);
        }
        else if ((onvp || pB(s, ONVP_ADD, false)) && !vpStatus.isEmpty()) {
          y0 += fm.getHeight();
          g.drawString(vpStatus, b.x + b.width - fm.stringWidth(vpStatus) - 8, y0);
        }
      }
      if (hasData && false) drawFlowMarks(g, dc, ds, fm);
      if (!hasData || (Double.isNaN(r) && !onvp && !amtMode)) return;
      if (amtMode) drawVwap(g, dc, s);

      boolean ladder = s.getBoolean(LADDER, true) && !Double.isNaN(r);
      double step = Math.max(0.5, 1.0);
      int count = s.getInteger(COUNT, 8);
      String len = s.getString(LENGTH, LEN_MIT);
      boolean whole = LEN_WHOLE.equals(len);
      int colW = fm.stringWidth("0000.0");
      int colX = b.x + b.width - colW - 6;
      int lineEnd = whole ? b.x + b.width : (ladder ? colX - 6 : b.x + b.width - 6);
      int labelRight = ladder ? colX - 6 : b.x + b.width - 6;

      if (ladder) {
        double centre = Math.round(last / r / step) * step;
        for (int j = -count; j <= count; j++) {
          double k = centre + j * step;
          int y = dc.translateValue(round(k * r, ins, s));
          if (y < b.y - 20 || y > b.y + b.height + 20) continue;
          String txt = fmtStrike(k);
          g.setColor(numColor);
          g.drawString(txt, b.x + b.width - fm.stringWidth(txt) - 6, y + fm.getAscent() / 2 - 1);
        }
      }

      if (!night && s.getBoolean(EM_LINES, true) && !Double.isNaN(emPts) && !Double.isNaN(emCentre)) {
        Stroke old = g.getStroke();
        g.setStroke(new BasicStroke(1f, BasicStroke.CAP_BUTT, BasicStroke.JOIN_MITER, 10f, new float[] {6f, 6f}, 0f));
        Color ec = withFade(new Color(168, 85, 247), 35);
        for (int sg : new int[] {1, -1}) {
          double v = emCentre + sg * emPts;
          int y = dc.translateValue(v);
          if (y < b.y || y > b.y + b.height) continue;
          g.setColor(ec);
          g.drawLine(b.x, y, lineEnd, y);
          g.drawString((sg > 0 ? "+1 EM " : "-1 EM ") + fmtPrice(round(v, ins, s), ins), b.x + 6, sg > 0 ? y - 3 : y + fm.getAscent() + 2);
        }
        g.setStroke(old);
      }

      PathInfo sp = s.getPath(STACK_LINE), op = s.getPath(SINGLE_LINE);
      Stroke stStack = strokeOf(sp, null), stSingle = strokeOf(op, new float[] {2f, 3f});
      Color sup = s.getColor(SUP_COLOR) != null ? s.getColor(SUP_COLOR) : new Color(34, 197, 94);
      Color res = s.getColor(RES_COLOR) != null ? s.getColor(RES_COLOR) : new Color(239, 68, 68);
      Color mix = s.getColor(MIX_COLOR) != null ? s.getColor(MIX_COLOR) : Color.GRAY;
      Color pair = readable(s.getColor(PAIR_COLOR) != null ? s.getColor(PAIR_COLOR) : Color.BLACK, bg);
      Color singleNyl = s.getColor(SINGLE_NYL) != null ? s.getColor(SINGLE_NYL) : Color.GRAY;
      int fade = s.getInteger(SINGLE_FADE, 55);
      boolean zone = "ZONE".equals(s.getString(DRAW_AS, "ZONE"));
      boolean oZone = "ZONE".equals(s.getString(SINGLE_DRAW, "ZONE"));
      double half = zone ? s.getDouble(ZONE, 5.0) : 0, oHalf = oZone ? s.getDouble(SINGLE_ZONE, 2.5) : 0;
      int look = s.getInteger(LOOKBACK, 1000);
      boolean showPrice = s.getBoolean(SHOW_PRICE, false), oLbl = s.getBoolean(SINGLE_LBL, true);
      String sLbl = s.getString(STACK_LBL, "FULL");
      boolean border = s.getBoolean(BORDER_ON, true), mid = s.getBoolean(MID_ON, false);
      PathInfo mp = s.getPath(MID_LINE);
      Stroke midStroke = strokeOf(mp, new float[] {4f, 4f});
      boolean midZoneCol = s.getBoolean(MID_ZCOL, true);
      Color midCol = mp != null && mp.getColor() != null ? mp.getColor() : Color.GRAY;
      int midFade = s.getInteger(MID_FADE, 0);
      boolean brdZoneCol = s.getBoolean(BRD_ZCOL, true);
      int brdFade = s.getInteger(BRD_FADE, 0);
      PathInfo sp0 = s.getPath(STACK_LINE), op0 = s.getPath(SINGLE_LINE);
      Color brdStack = sp0 != null && sp0.getColor() != null ? sp0.getColor() : Color.GRAY;
      Color brdSingle = op0 != null && op0.getColor() != null ? op0.getColor() : Color.GRAY;
      boolean hideStacks = "HIDE".equals(s.getString(DRAW_AS, "ZONE")), hideSingles = "HIDE".equals(s.getString(SINGLE_DRAW, "ZONE"));

      // singles first (faded), then stacks on top; labels top to bottom so they don't overlap
      List<Level> order = new ArrayList<>();
      for (Level lv : lvls) if (!lv.stack) order.add(lv);
      for (Level lv : lvls) if (lv.stack) order.add(lv);
      List<int[]> labelYs = new ArrayList<>();
      for (Level lv : order) {
        if (lv.stack ? hideStacks : hideSingles) continue;
        boolean isZone = lv.stack ? zone : oZone;
        double h = lv.stack ? half : oHalf;
        double top = lv.price + h, bot = lv.price - h;
        int y = dc.translateValue(lv.price), yt = dc.translateValue(top), yb = dc.translateValue(bot);
        if (yb < b.y - 2 || yt > b.y + b.height + 2) continue;
        Color vpc = s.getColor(VP_COLOR) != null ? s.getColor(VP_COLOR) : new Color(143, 211, 230);
        Color lvc = s.getColor(LVL_COLOR) != null ? s.getColor(LVL_COLOR) : new Color(232, 176, 75);
        Color base = lv.side == 10 ? lvc : lv.side == 8 ? vpc : lv.side == 9 ? (lv.stack ? pair : singleNyl) : lv.side == 1 ? sup : lv.side == -1 ? res : mix;
        Color col = lv.stack ? base : withFade(base, fade);
        Stroke st = lv.stack ? stStack : stSingle;

        int x1 = b.x;
        if (LEN_MIT.equals(len)) {
          int end = ds.size() - 1, stop = Math.max(0, end - look), hit = stop;
          for (int i = end - 1; i >= stop; i--) {
            if (ds.getHigh(i) >= bot && ds.getLow(i) <= top) { hit = i; break; }
          }
          x1 = Math.max(b.x, dc.translateTime(ds.getStartTime(hit)));
        }
        if (x1 >= lineEnd) x1 = lineEnd - 1;

        if (isZone) {
          Composite old = g.getComposite();
          g.setComposite(AlphaComposite.getInstance(AlphaComposite.SRC_OVER, lv.stack ? 0.14f : 0.07f));
          g.setColor(base);
          g.fillRect(x1, Math.min(yt, yb), lineEnd - x1, Math.max(1, Math.abs(yb - yt)));
          g.setComposite(old);
          g.setColor(col);
          if (border) {
            g.setColor(withFade(brdZoneCol ? col : (lv.stack ? brdStack : brdSingle), brdFade));
            g.setStroke(st);
            g.drawLine(x1, yt, lineEnd, yt);
            g.drawLine(x1, yb, lineEnd, yb);
          }
          if (mid) {
            g.setColor(withFade(midZoneCol ? col : midCol, midFade));
            g.setStroke(midStroke);
            g.drawLine(x1, y, lineEnd, y);
          }
        }
        else {
          g.setColor(col);
          g.setStroke(st);
          g.drawLine(x1, y, lineEnd, y);
        }

        if (!lv.stack && !oLbl) continue;
        if (lv.stack && "NONE".equals(sLbl)) continue;
        String txt = !lv.stack ? lv.text
            : "STAR".equals(sLbl) ? STAR + lv.count
            : "NOSTAR".equals(sLbl) ? lv.text.replaceFirst("^" + STAR + "\\d+\\s*", "")
            : lv.text;
        if (showPrice) txt = txt + "  " + fmtPrice(lv.price, ins);
        int ly = (isZone ? Math.min(yt, yb) : y) - 3;
        int gap = fm.getAscent();
        boolean clash = false;
        for (int[] o : labelYs) if (Math.abs(o[0] - ly) < gap && (lv.stack || o[1] == 0)) { clash = true; break; }
        if (clash && !lv.stack) continue;          // a faded single label never covers another label
        labelYs.add(new int[] {ly, lv.stack ? 1 : 0});
        g.setColor(col);
        g.drawString(txt, labelRight - fm.stringWidth(txt) - 4, ly);
        if (lv.stack && false && heavyAt(lv.price, h, r)) {
          String sk = " skip · heavy vol ";
          int sw = fm.stringWidth(sk), sx = labelRight - fm.stringWidth(txt) - 10 - sw;
          g.setColor(new Color(239, 159, 39));
          g.fillRoundRect(sx, ly - fm.getAscent(), sw, fm.getHeight(), 6, 6);
          g.setColor(new Color(65, 36, 2));
          g.drawString(sk, sx, ly - 1);
        }
      }
    }
  }
}
