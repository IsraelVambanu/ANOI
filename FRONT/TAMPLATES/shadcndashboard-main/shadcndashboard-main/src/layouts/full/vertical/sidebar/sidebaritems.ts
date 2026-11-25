import { BarChart3, FileText, Gauge, Layers3, MapPin, SlidersHorizontal, Waypoints } from "lucide-react";
import { uniqueId } from "lodash";
import type { LucideIcon } from "lucide-react";

export interface ChildItem {
  id?: number | string; name: string; icon?: LucideIcon; items?: ChildItem[];
  item?: unknown; url?: string; color?: string; disabled?: boolean; subtitle?: string;
  badge?: boolean; badgeType?: string; badgeContent?: string; isActive?: boolean;
  external?: boolean; isPro?: boolean;
}
export interface MenuItem {
  heading?: string; name?: string; icon?: LucideIcon; id?: number; to?: string;
  item?: MenuItem[]; items?: ChildItem[]; url?: string; disabled?: boolean; subtitle?: string;
  badgeType?: string; badge?: boolean; badgeContent?: string; isActive?: boolean; isPro?: boolean;
}
const SidebarContent: MenuItem[] = [{ heading: "ANOI · INTELLIGENCE", items: [
  { id: uniqueId(), name: "Visão geral", icon: Gauge, url: "/" },
  { id: uniqueId(), name: "Mapa de queima", icon: MapPin, url: "/mapa" },
  { id: uniqueId(), name: "Séries temporais", icon: BarChart3, url: "/series" },
  { id: uniqueId(), name: "Contexto", icon: Layers3, url: "/contexto" },
  { id: uniqueId(), name: "Prioridade", icon: SlidersHorizontal, url: "/prioridade" },
  { id: uniqueId(), name: "Equilíbrio", icon: Waypoints, url: "/equilibrio" },
  { id: uniqueId(), name: "Ficha de oportunidade", icon: FileText, url: "/ficha" },
]}];

export default SidebarContent;
