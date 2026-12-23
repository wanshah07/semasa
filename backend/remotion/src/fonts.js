/* The two faces of every film, whatever its style (Wan, 23 Dec 2026: "MAKE SURE ALL SINGLE CARD, MOTION, VIDEO ALSO APPLY SAME
   FONTS"): Lora bold for the heading, Open Sans for every other word, the pair the cards and the HyperFrames films use
   (backend/semasa/film_fonts.py). Bundled, because the worker's browser has neither. */
import lora from "@fontsource-variable/lora/files/lora-latin-wght-normal.woff2";
import loraExt from "@fontsource-variable/lora/files/lora-latin-ext-wght-normal.woff2";
import sans from "@fontsource-variable/open-sans/files/open-sans-latin-wght-normal.woff2";
import sansExt from "@fontsource-variable/open-sans/files/open-sans-latin-ext-wght-normal.woff2";
import sansGreek from "@fontsource-variable/open-sans/files/open-sans-greek-wght-normal.woff2";
import sansMath from "@fontsource-variable/open-sans/files/open-sans-math-wght-normal.woff2";

export const TITLE = 'Lora, "Open Sans", Georgia, serif';
export const SANS = '"Open Sans", system-ui, -apple-system, "Segoe UI", sans-serif';

const LATIN = "U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD";
const EXT = "U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,U+0329,U+1D00-1DBF,U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C0,U+2113,U+2C60-2C7F,U+A720-A7FF";
const FACES = [["Lora", lora, LATIN, "400 700"], ["Lora", loraExt, EXT, "400 700"], ["Open Sans", sans, LATIN, "300 800"], ["Open Sans", sansExt, EXT, "300 800"],
  ["Open Sans", sansGreek, "U+0370-03FF", "300 800"], ["Open Sans", sansMath, "U+2070-209F,U+2200-2211,U+2213-2214,U+2216-22FF", "300 800"]];

let ready = null;
/** Resolves when every face is in the page (once per page, however many ask). A face that will not load is left out. */
export const loadFonts = () => {
  ready ||= Promise.all(FACES.map(([family, url, unicodeRange, weight]) =>
    new FontFace(family, `url(${url})`, { weight, unicodeRange }).load().then((f) => document.fonts.add(f)).catch(() => null)));
  return ready;
};
