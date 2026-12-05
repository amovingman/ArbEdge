import { useCurrentFrame, useVideoConfig } from "remotion";
import narration from "../public/audio/metadata.json";
import { BasicCaptions } from "./basic-captions.element";

export const DemoCaptions = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const seconds = frame / fps;
  if (
    !narration.some(
      (clip) =>
        seconds >= clip.start_seconds &&
        seconds < clip.start_seconds + clip.duration_seconds,
    )
  )
    return null;
  return (
    <BasicCaptions
      name="Authored narration captions"
      captions={[
        {
          text: "ArbEdge finds cross book price",
          startMs: 300,
          endMs: 2177,
          timestampMs: null,
          confidence: null,
          pageBreakAfter: true,
        },
        {
          text: "gaps, then checks the paper",
          startMs: 2177,
          endMs: 4053,
          timestampMs: null,
          confidence: null,
          pageBreakAfter: true,
        },
        {
          text: "stakes.",
          startMs: 4053,
          endMs: 4429,
          timestampMs: null,
          confidence: null,
          pageBreakAfter: true,
        },
        {
          text: "Recorded odds enter one normalized",
          startMs: 5400,
          endMs: 7732,
          timestampMs: null,
          confidence: null,
          pageBreakAfter: true,
        },
        {
          text: "market. WebSockets deliver ranked opportunities,",
          startMs: 7732,
          endMs: 10064,
          timestampMs: null,
          confidence: null,
          pageBreakAfter: true,
        },
        {
          text: "with source and freshness visible.",
          startMs: 10064,
          endMs: 12396,
          timestampMs: null,
          confidence: null,
          pageBreakAfter: true,
        },
        {
          text: "This three way market covers",
          startMs: 14400,
          endMs: 16512,
          timestampMs: null,
          confidence: null,
          pageBreakAfter: true,
        },
        {
          text: "every outcome. The optimizer splits",
          startMs: 16512,
          endMs: 18624,
          timestampMs: null,
          confidence: null,
          pageBreakAfter: true,
        },
        {
          text: "a hundred unit budget, then",
          startMs: 18624,
          endMs: 20736,
          timestampMs: null,
          confidence: null,
          pageBreakAfter: true,
        },
        {
          text: "checks profit after stake increments.",
          startMs: 20736,
          endMs: 22848,
          timestampMs: null,
          confidence: null,
          pageBreakAfter: true,
        },
        {
          text: "Across fifteen simulated books and",
          startMs: 26400,
          endMs: 28333,
          timestampMs: null,
          confidence: null,
          pageBreakAfter: true,
        },
        {
          text: "one thousand markets, the complete",
          startMs: 28333,
          endMs: 30266,
          timestampMs: null,
          confidence: null,
          pageBreakAfter: true,
        },
        {
          text: "scan measured one hundred forty",
          startMs: 30266,
          endMs: 32199,
          timestampMs: null,
          confidence: null,
          pageBreakAfter: true,
        },
        {
          text: "six milliseconds at the ninety",
          startMs: 32199,
          endMs: 34131,
          timestampMs: null,
          confidence: null,
          pageBreakAfter: true,
        },
        {
          text: "fifth percentile, on Apple M",
          startMs: 34131,
          endMs: 36064,
          timestampMs: null,
          confidence: null,
          pageBreakAfter: true,
        },
        {
          text: "three.",
          startMs: 36064,
          endMs: 36451,
          timestampMs: null,
          confidence: null,
          pageBreakAfter: true,
        },
        {
          text: "A separate historical sample yielded",
          startMs: 38400,
          endMs: 40600,
          timestampMs: null,
          confidence: null,
          pageBreakAfter: true,
        },
        {
          text: "fifty two episodes, with fifty",
          startMs: 40600,
          endMs: 42799,
          timestampMs: null,
          confidence: null,
          pageBreakAfter: true,
        },
        {
          text: "feasible under explicit paper assumptions.",
          startMs: 42799,
          endMs: 44999,
          timestampMs: null,
          confidence: null,
          pageBreakAfter: true,
        },
        {
          text: "Actual lifetimes and returns are",
          startMs: 44999,
          endMs: 47198,
          timestampMs: null,
          confidence: null,
          pageBreakAfter: true,
        },
        {
          text: "unknown.",
          startMs: 47198,
          endMs: 47638,
          timestampMs: null,
          confidence: null,
          pageBreakAfter: true,
        },
        {
          text: "Run the replay, reproduce the",
          startMs: 48400,
          endMs: 50327,
          timestampMs: null,
          confidence: null,
          pageBreakAfter: true,
        },
        {
          text: "benchmark, and inspect the evidence",
          startMs: 50327,
          endMs: 52255,
          timestampMs: null,
          confidence: null,
          pageBreakAfter: true,
        },
        {
          text: "in the repository.",
          startMs: 52255,
          endMs: 53411,
          timestampMs: null,
          confidence: null,
          pageBreakAfter: true,
        },
      ]}
      width={1700}
      combineTokensWithinMilliseconds={0}
      style={{ position: "absolute", left: 110, bottom: 70 }}
    />
  );
};
