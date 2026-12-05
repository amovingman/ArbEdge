import { Video } from "@remotion/media";
import {
  CanvasImage,
  Interactive,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import evidence from "../public/evidence.json";
import "./fonts";

const OpeningInner = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return (
    <>
      <CanvasImage
        name="Captured opportunity monitor"
        src={staticFile("capture/desktop.png")}
        style={{
          position: "absolute",
          left: 1020,
          top: 160,
          width: 960,
          opacity: 0.65,
        }}
      />
      <div
        style={{
          position: "absolute",
          inset: 0,
          background: "linear-gradient(90deg, #171719 42%, transparent 82%)",
        }}
      />
      <Interactive.Div
        name="Opening title"
        style={{
          position: "absolute",
          left: 96,
          top: 220,
          fontSize: 112,
          fontWeight: 700,
          lineHeight: 1.04,
          letterSpacing: -5,
          opacity: interpolate(frame, [0, 0.5 * fps], [0, 1], {
            extrapolateRight: "clamp",
          }),
          translate: interpolate(
            frame,
            [0, 0.5 * fps],
            ["0px 14px", "0px 0px"],
            { extrapolateRight: "clamp" },
          ),
        }}
      >
        Find the gap.
        <br />
        Check the stakes.
      </Interactive.Div>
      <Interactive.Div
        name="Opening explanation"
        style={{
          position: "absolute",
          left: 100,
          top: 520,
          fontSize: 38,
          color: "#a0a2a9",
          lineHeight: 1.45,
        }}
      >
        Two-way and three-way arbitrage.
        <br />
        From compatible quotes to paper allocation.
      </Interactive.Div>
      <Interactive.Div
        name="Demo source disclosure"
        style={{
          position: "absolute",
          left: 100,
          top: 754,
          fontSize: 28,
          color: "#79a9e3",
        }}
      >
        Recorded demo · fictional events and books
      </Interactive.Div>
    </>
  );
};
export const Opening = Interactive.create({
  Component: OpeningInner,
  layout: "absolute-fill",
});

const StreamInner = () => {
  const { fps } = useVideoConfig();
  return (
    <>
      <Interactive.Div
        name="Stream title"
        style={{
          position: "absolute",
          left: 96,
          top: 150,
          fontSize: 64,
          fontWeight: 600,
          letterSpacing: -2,
        }}
      >
        Prices move. The monitor keeps up.
      </Interactive.Div>
      <div
        style={{
          position: "absolute",
          left: 96,
          top: 260,
          width: 1728,
          height: 590,
          overflow: "hidden",
          border: "1px solid #343439",
          borderRadius: 8,
        }}
      >
        <Video
          name="Actual dashboard recording"
          src={staticFile("capture/dashboard.webm")}
          trimBefore={2 * fps}
          durationInFrames={9 * fps}
          muted
          style={{
            position: "absolute",
            width: 1728,
            height: 1080,
            top: -270,
            left: 0,
          }}
        />
      </div>
      <Interactive.Div
        name="Stream disclosure"
        style={{
          position: "absolute",
          left: 110,
          top: 810,
          fontSize: 25,
          color: "#79a9e3",
          backgroundColor: "#171719",
          padding: "8px 18px",
        }}
      >
        Real WebSocket updates from the fictional replay
      </Interactive.Div>
    </>
  );
};
export const Stream = Interactive.create({
  Component: StreamInner,
  layout: "absolute-fill",
});

const StakesInner = () => {
  const selected = evidence.selected_candidate;
  return (
    <>
      <Interactive.Div
        name="Stake example title"
        style={{
          position: "absolute",
          left: 96,
          top: 148,
          fontSize: 64,
          fontWeight: 600,
          letterSpacing: -2,
        }}
      >
        One market. Every outcome covered.
      </Interactive.Div>
      <Interactive.Div
        name="Selected event"
        style={{
          position: "absolute",
          left: 100,
          top: 247,
          fontSize: 38,
          color: "#a0a2a9",
        }}
      >
        Eastport vs Hillcrest · three-way regulation
      </Interactive.Div>
      <div style={{ position: "absolute", left: 100, top: 340, width: 1130 }}>
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "1.4fr 1fr 1fr",
            fontSize: 25,
            color: "#a0a2a9",
            paddingBottom: 20,
            borderBottom: "1px solid #343439",
          }}
        >
          <span>Outcome / book</span>
          <span>Decimal price</span>
          <span>Paper stake</span>
        </div>
        {selected.legs.map((leg, index) => (
          <div
            key={leg.outcome_id}
            style={{
              display: "grid",
              gridTemplateColumns: "1.4fr 1fr 1fr",
              alignItems: "center",
              height: 106,
              borderBottom: "1px solid #343439",
            }}
          >
            <div>
              <span style={{ fontSize: 40, textTransform: "capitalize" }}>
                {leg.outcome_id}
              </span>
              <span style={{ fontSize: 23, color: "#a0a2a9", marginLeft: 18 }}>
                {leg.sportsbook_id}
              </span>
            </div>
            <span style={{ fontSize: 48, fontFamily: "IBM Plex Mono" }}>
              {Number(leg.decimal_odds).toFixed(2)}
            </span>
            <span style={{ fontSize: 48, fontFamily: "IBM Plex Mono" }}>
              {Number(selected.preview.stakes[index]).toFixed(2)}{" "}
              <span style={{ fontSize: 26, color: "#a0a2a9" }}>u</span>
            </span>
          </div>
        ))}
      </div>
      <CanvasImage
        name="Actual captured stake panel"
        src={staticFile("capture/stakes.png")}
        style={{
          position: "absolute",
          left: 1418,
          top: 145,
          width: 340,
          height: 706,
        }}
      />
      <div
        style={{
          position: "absolute",
          left: 100,
          top: 744,
          display: "grid",
          gridTemplateColumns: "480px 1fr",
          gap: 50,
        }}
      >
        <div>
          <div style={{ fontSize: 24, color: "#a0a2a9" }}>
            Implied probability sum
          </div>
          <div
            style={{ fontFamily: "IBM Plex Mono", fontSize: 42, marginTop: 10 }}
          >
            {Number(selected.implied_sum).toFixed(5)} &lt; 1
          </div>
        </div>
        <div>
          <div style={{ fontSize: 24, color: "#a0a2a9" }}>
            Worst modeled net profit
          </div>
          <div
            style={{
              fontFamily: "IBM Plex Mono",
              fontSize: 42,
              color: "#75bda6",
              marginTop: 10,
            }}
          >
            +{Number(selected.preview.worst_profit).toFixed(2)} u
          </div>
        </div>
      </div>
      <Interactive.Div
        name="Preview assumptions"
        style={{
          position: "absolute",
          left: 100,
          top: 861,
          fontSize: 25,
          color: "#a0a2a9",
        }}
      >
        100 u budget · 0.01 u increments · default zero fees · execution
        unverified
      </Interactive.Div>
    </>
  );
};
export const Stakes = Interactive.create({
  Component: StakesInner,
  layout: "absolute-fill",
});

const BookStrip = () => {
  const frame = useCurrentFrame();
  return (
    <div
      style={{ display: "grid", gridTemplateColumns: "repeat(15,1fr)", gap: 8 }}
    >
      {Array.from({ length: 15 }, (_, index) => (
        <div
          key={index}
          style={{
            borderTop: "2px solid #79a9e3",
            paddingTop: 14,
            opacity: interpolate(
              frame,
              [index * 2, index * 2 + 10],
              [0.25, 1],
              { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
            ),
          }}
        >
          <div
            style={{
              fontFamily: "IBM Plex Mono",
              fontSize: 20,
              color: "#a0a2a9",
              marginBottom: 12,
            }}
          >
            B{String(index + 1).padStart(2, "0")}
          </div>
          <div style={{ height: 12, background: "#79a9e3", opacity: 0.7 }} />
          <div
            style={{
              height: 12,
              background: "#79a9e3",
              opacity: 0.4,
              marginTop: 6,
            }}
          />
          <div
            style={{
              height: 12,
              background: "#79a9e3",
              opacity: 0.2,
              marginTop: 6,
            }}
          />
        </div>
      ))}
    </div>
  );
};
const BenchmarkInner = () => (
  <>
    <Interactive.Div
      name="Benchmark title"
      style={{
        position: "absolute",
        left: 96,
        top: 148,
        fontSize: 64,
        fontWeight: 600,
        letterSpacing: -2,
      }}
    >
      Full scan. Fully ranked.
    </Interactive.Div>
    <div style={{ position: "absolute", left: 96, top: 265 }}>
      <div style={{ fontSize: 30, color: "#79a9e3" }}>
        Dense synthetic workload · p95
      </div>
      <div
        style={{
          fontFamily: "IBM Plex Mono",
          fontSize: 174,
          letterSpacing: -12,
          marginTop: 15,
          color: "#f3f3f5",
        }}
      >
        {evidence.dense_p95_ms.toFixed(1)}
        <span
          style={{
            fontSize: 60,
            letterSpacing: -2,
            marginLeft: 30,
            color: "#a0a2a9",
          }}
        >
          ms
        </span>
      </div>
    </div>
    <div
      style={{
        position: "absolute",
        left: 1160,
        top: 290,
        borderLeft: "1px solid #343439",
        paddingLeft: 50,
      }}
    >
      <div style={{ fontSize: 28, color: "#a0a2a9" }}>
        Sparse workload · p95
      </div>
      <div style={{ fontFamily: "IBM Plex Mono", fontSize: 78, marginTop: 16 }}>
        {evidence.sparse_p95_ms.toFixed(1)}{" "}
        <span style={{ fontSize: 38, color: "#a0a2a9" }}>ms</span>
      </div>
      <div style={{ fontSize: 28, color: "#a0a2a9", marginTop: 38 }}>
        Apple M3 · Python 3.12
        <br />
        20 warmups · 200 timed runs
      </div>
    </div>
    <div style={{ position: "absolute", left: 100, top: 566, width: 1720 }}>
      <BookStrip />
    </div>
    <div style={{ position: "absolute", left: 100, top: 730, fontSize: 38 }}>
      15 simulated books · 1,000 markets · 37,500 quotes
    </div>
    <div
      style={{
        position: "absolute",
        left: 100,
        top: 797,
        fontSize: 30,
        color: "#a0a2a9",
      }}
    >
      1.8 million combinations · grouping through materialized ranked output
    </div>
    <div
      style={{
        position: "absolute",
        left: 100,
        top: 854,
        fontSize: 24,
        color: "#a0a2a9",
      }}
    >
      500 two-way + 500 three-way markets · reference revision 83976fb ·
      provider / solver / I/O measured separately
    </div>
  </>
);
export const Benchmark = Interactive.create({
  Component: BenchmarkInner,
  layout: "absolute-fill",
});

const HistoryInner = () => (
  <>
    <Interactive.Div
      name="Historical title"
      style={{
        position: "absolute",
        left: 96,
        top: 148,
        fontSize: 64,
        fontWeight: 600,
        letterSpacing: -2,
      }}
    >
      A separate historical replay.
    </Interactive.Div>
    <div
      style={{
        position: "absolute",
        left: 100,
        top: 265,
        fontSize: 36,
        color: "#a0a2a9",
      }}
    >
      2 three-way markets · 11 books overall · 10 per market
    </div>
    <div
      style={{
        position: "absolute",
        left: 100,
        top: 400,
        width: 1720,
        display: "grid",
        gridTemplateColumns: "1fr 100px 1fr 100px 1fr",
        alignItems: "center",
      }}
    >
      <div>
        <div style={{ fontFamily: "IBM Plex Mono", fontSize: 150 }}>
          {evidence.historical.raw_detections}
        </div>
        <div style={{ fontSize: 32, color: "#a0a2a9" }}>Raw detections</div>
      </div>
      <span style={{ fontSize: 54, color: "#79a9e3" }}>→</span>
      <div>
        <div style={{ fontFamily: "IBM Plex Mono", fontSize: 150 }}>
          {evidence.historical.unique_episodes}
        </div>
        <div style={{ fontSize: 32, color: "#a0a2a9" }}>Unique episodes</div>
      </div>
      <span style={{ fontSize: 54, color: "#79a9e3" }}>→</span>
      <div>
        <div
          style={{
            fontFamily: "IBM Plex Mono",
            fontSize: 150,
            color: "#75bda6",
          }}
        >
          {evidence.historical.modeled_feasible_episodes}
        </div>
        <div style={{ fontSize: 32, color: "#a0a2a9" }}>Modeled feasible</div>
      </div>
    </div>
    <Interactive.Div
      name="Historical limitations"
      style={{
        position: "absolute",
        left: 100,
        top: 738,
        fontSize: 34,
        lineHeight: 1.5,
      }}
    >
      Static captures, replayed on a 60-second grid.
      <br />
      Actual arb lifetimes and realized returns are unknown.
    </Interactive.Div>
    <Interactive.Div
      name="Data attribution"
      style={{
        position: "absolute",
        left: 100,
        top: 854,
        fontSize: 24,
        color: "#a0a2a9",
      }}
    >
      Odds data: SharpAPI, Sports Betting Odds Sample Dataset, 2026 · CC BY 4.0
      · costs and execution assumptions documented
    </Interactive.Div>
  </>
);
export const History = Interactive.create({
  Component: HistoryInner,
  layout: "absolute-fill",
});

const ClosingInner = () => (
  <>
    <Interactive.Div
      name="Closing title"
      style={{
        position: "absolute",
        left: 96,
        top: 190,
        fontSize: 106,
        fontWeight: 700,
        lineHeight: 1.04,
        letterSpacing: -4,
      }}
    >
      Replay it.
      <br />
      Measure it.
    </Interactive.Div>
    <div
      style={{
        position: "absolute",
        left: 1060,
        top: 242,
        fontFamily: "IBM Plex Mono",
        fontSize: 34,
        lineHeight: 2.3,
        color: "#79a9e3",
      }}
    >
      docker compose up --build
      <br />
      make release-benchmark
      <br />
      make backtest
    </div>
    <Interactive.Div
      name="Repository"
      style={{ position: "absolute", left: 100, top: 600, fontSize: 48 }}
    >
      github.com/amovingman/ArbEdge
    </Interactive.Div>
    <Interactive.Div
      name="Release stack"
      style={{
        position: "absolute",
        left: 100,
        top: 704,
        fontSize: 28,
        color: "#a0a2a9",
        lineHeight: 1.7,
      }}
    >
      Python · FastAPI · NumPy · SciPy · PostgreSQL · Redis
      <br />
      WebSockets · Docker · pytest · GitHub Actions
    </Interactive.Div>
    <Interactive.Div
      name="Paper scope"
      style={{
        position: "absolute",
        left: 100,
        top: 850,
        fontSize: 26,
        color: "#75bda6",
      }}
    >
      Paper analysis and reproducible evidence.
    </Interactive.Div>
  </>
);
export const Closing = Interactive.create({
  Component: ClosingInner,
  layout: "absolute-fill",
});
