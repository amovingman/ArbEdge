import React from "react";
import { Audio } from "@remotion/media";
import { AbsoluteFill, Track, staticFile, useVideoConfig } from "remotion";
import { Benchmark, Closing, History, Opening, Stakes, Stream } from "./Scenes";
import { DemoCaptions } from "./Captions";
import "./fonts";

export const ArbEdgeDemo: React.FC = () => {
  const { fps } = useVideoConfig();
  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#171719",
        color: "#f3f3f5",
        fontFamily: "Public Sans",
      }}
    >
      <Track name="Demo scenes">
        <Opening name="Purpose" durationInFrames={5 * fps} />
        <Stream
          name="Replay stream"
          from={5 * fps}
          durationInFrames={9 * fps}
        />
        <Stakes
          name="Three-way stake inspection"
          from={14 * fps}
          durationInFrames={12 * fps}
        />
        <Benchmark
          name="Measured synthetic scan"
          from={26 * fps}
          durationInFrames={12 * fps}
        />
        <History
          name="Historical replay result"
          from={38 * fps}
          durationInFrames={10 * fps}
        />
        <Closing
          name="Reproduce the evidence"
          from={48 * fps}
          durationInFrames={6 * fps}
        />
      </Track>
      <div
        style={{
          position: "absolute",
          left: 96,
          top: 58,
          fontSize: 37,
          fontWeight: 700,
          letterSpacing: -1,
        }}
      >
        ArbEdge
        <span
          style={{
            fontWeight: 400,
            fontSize: 24,
            color: "#a0a2a9",
            marginLeft: 30,
          }}
        >
          Sportsbook arbitrage engine
        </span>
      </div>
      <div
        style={{
          position: "absolute",
          right: 96,
          top: 70,
          fontSize: 22,
          color: "#a0a2a9",
        }}
      >
        Paper analysis
      </div>
      <Track name="Local synthetic narration">
        <Audio
          name="Purpose narration"
          src={staticFile("audio/opening.wav")}
          from={0.3 * fps}
        />
        <Audio
          name="Stream narration"
          src={staticFile("audio/stream.wav")}
          from={5.4 * fps}
        />
        <Audio
          name="Stake narration"
          src={staticFile("audio/stakes.wav")}
          from={14.4 * fps}
        />
        <Audio
          name="Benchmark narration"
          src={staticFile("audio/benchmark.wav")}
          from={26.4 * fps}
        />
        <Audio
          name="Historical narration"
          src={staticFile("audio/history.wav")}
          from={38.4 * fps}
        />
        <Audio
          name="Closing narration"
          src={staticFile("audio/closing.wav")}
          from={48.4 * fps}
        />
      </Track>
      <DemoCaptions />
    </AbsoluteFill>
  );
};
