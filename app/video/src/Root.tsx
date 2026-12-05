import React from "react";
import { Composition, Folder } from "remotion";
import { ArbEdgeDemo } from "./Composition";
import { Benchmark, Closing, History, Opening, Stakes, Stream } from "./Scenes";

export const RemotionRoot: React.FC = () => (
  <>
    <Composition
      id="ArbEdgeDemo"
      component={ArbEdgeDemo}
      durationInFrames={1620}
      fps={30}
      width={1920}
      height={1080}
    />
    <Folder name="Scenes">
      <Composition
        id="Opening"
        component={Opening}
        durationInFrames={150}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={{
          style: {
            backgroundColor: "#171719",
            color: "#f3f3f5",
            fontFamily: "Public Sans",
          },
        }}
      />
      <Composition
        id="Stream"
        component={Stream}
        durationInFrames={270}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={{
          style: {
            backgroundColor: "#171719",
            color: "#f3f3f5",
            fontFamily: "Public Sans",
          },
        }}
      />
      <Composition
        id="Stakes"
        component={Stakes}
        durationInFrames={360}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={{
          style: {
            backgroundColor: "#171719",
            color: "#f3f3f5",
            fontFamily: "Public Sans",
          },
        }}
      />
      <Composition
        id="Benchmark"
        component={Benchmark}
        durationInFrames={360}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={{
          style: {
            backgroundColor: "#171719",
            color: "#f3f3f5",
            fontFamily: "Public Sans",
          },
        }}
      />
      <Composition
        id="History"
        component={History}
        durationInFrames={300}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={{
          style: {
            backgroundColor: "#171719",
            color: "#f3f3f5",
            fontFamily: "Public Sans",
          },
        }}
      />
      <Composition
        id="Closing"
        component={Closing}
        durationInFrames={180}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={{
          style: {
            backgroundColor: "#171719",
            color: "#f3f3f5",
            fontFamily: "Public Sans",
          },
        }}
      />
    </Folder>
  </>
);
