import {
  BookOpen,
  Box,
  BrainCircuit,
  Clapperboard,
  Film,
  FolderOpen,
  ImagePlay,
  Info,
  LayoutDashboard,
  Mic,
  Mountain,
  Settings,
  Type,
  UserRound,
  type LucideIcon,
} from "lucide-react";
import type { Dictionary } from "@/locales/fr";

type NavKey = Exclude<
  keyof Dictionary["nav"],
  "home" | "sectionCreate" | "sectionLibrary" | "sectionSystem" | "upcomingHint" | "openMenu" | "closeMenu" | "mainNavigation"
>;

/** `phase` présent = page d'information sur une fonctionnalité pas encore développée ("later" : sans phase fixée). */
export type UpcomingPhase = number | "later";
export type NavItem = { key: NavKey; icon: LucideIcon; href: string; phase?: UpcomingPhase };
export type NavSection = { key: "sectionCreate" | "sectionLibrary" | "sectionSystem" | null; items: NavItem[] };

export const NAVIGATION: NavSection[] = [
  { key: null, items: [{ key: "dashboard", icon: LayoutDashboard, href: "/dashboard" }] },
  {
    key: "sectionCreate",
    items: [
      { key: "realistic", icon: Clapperboard, href: "/studio/realistic" },
      { key: "animation3d", icon: Box, href: "/studio/animation-3d" },
      { key: "textToVideo", icon: Type, href: "/studio/text-to-video" },
      { key: "imageToVideo", icon: ImagePlay, href: "/studio/image-to-video", phase: "later" },
      { key: "characterStudio", icon: UserRound, href: "/characters" },
      { key: "sceneGenerator", icon: Mountain, href: "/scenes" },
      { key: "voiceStudio", icon: Mic, href: "/voice" },
      { key: "videoEditor", icon: Film, href: "/editor" },
    ],
  },
  {
    key: "sectionLibrary",
    items: [
      { key: "projects", icon: FolderOpen, href: "/projects" },
      { key: "models", icon: BrainCircuit, href: "/models" },
    ],
  },
  {
    key: "sectionSystem",
    items: [
      { key: "settings", icon: Settings, href: "/settings" },
      { key: "guide", icon: BookOpen, href: "/guide" },
      { key: "about", icon: Info, href: "/about" },
    ],
  },
];

/** Route du studio correspondant à chaque univers. */
export const STUDIO_ROUTE = {
  realistic: "/studio/realistic",
  animation3d: "/studio/animation-3d",
  free: "/studio/text-to-video",
} as const;
