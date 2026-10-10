import type { ComponentType } from "react";
import type { LayoutArchetype } from "@/context/SettingsContext";
import type { ArchetypeLayoutProps } from "./types";
import {
  NordicSageLayout,
  TerminalMatrixLayout,
  AcidBrutalistLayout,
  SwissEditorialLayout,
  CosmicAuroraLayout,
  TeenageSynthLayout,
  TokyoCyberpunkLayout,
  VogueMinimalLayout,
  KindleEpaperLayout,
  RetroMacintoshLayout,
  LiquidGlassLayout,
} from "./index";

/** Creative Formats: the layout the home page renders for each choice in Settings. Typed as a full Record so a new format cannot be added without a layout. */
export const ARCHETYPE_LAYOUTS: Record<LayoutArchetype, ComponentType<ArchetypeLayoutProps>> = {
  "nordic-sage": NordicSageLayout,
  "terminal-matrix": TerminalMatrixLayout,
  "acid-brutalist": AcidBrutalistLayout,
  "swiss-editorial": SwissEditorialLayout,
  "cosmic-aurora": CosmicAuroraLayout,
  "teenage-synth": TeenageSynthLayout,
  "tokyo-cyberpunk": TokyoCyberpunkLayout,
  "vogue-minimal": VogueMinimalLayout,
  "kindle-epaper": KindleEpaperLayout,
  "retro-macintosh": RetroMacintoshLayout,
  "liquid-glass": LiquidGlassLayout,
};
