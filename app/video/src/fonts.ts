import { loadFont } from "@remotion/fonts";
import { staticFile } from "remotion";

void Promise.all([
  loadFont({
    family: "Public Sans",
    url: staticFile("fonts/public-sans.woff2"),
    weight: "400 700",
  }),
  loadFont({
    family: "IBM Plex Mono",
    url: staticFile("fonts/ibm-plex-mono.woff2"),
    weight: "400",
  }),
]);
