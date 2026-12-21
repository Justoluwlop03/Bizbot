import {
  BarChart3,
  BellRing,
  Bot,
  BookOpenText,
  CalendarClock,
  Coins,
  Gem,
  LayoutDashboard,
  MessagesSquare,
  ScrollText,
  Settings,
  ShoppingBag,
} from "lucide-react";

export type NavItem = {
  href: string;
  label: string;
  hint: string;
  icon: typeof Gem;
  keywords?: string;
  ownerOnly?: boolean;
  badge?: "approvals" | "rates";
};

export const NAV: { group: string; items: NavItem[] }[] = [
  {
    group: "Shop",
    items: [
      { href: "/", label: "Dashboard", hint: "Today at a glance", icon: LayoutDashboard, keywords: "dashboard overview" },
      { href: "/rates", label: "Gold rates", hint: "Set today's price per gram", icon: Coins, keywords: "price prices karat today", badge: "rates" },
      { href: "/products", label: "Products", hint: "Your catalogue, photos and prices", icon: Gem, keywords: "items jewellery catalogue stock" },
    ],
  },
  {
    group: "Sales",
    items: [
      { href: "/conversations", label: "Conversations", hint: "Every customer conversation", icon: MessagesSquare, keywords: "conversations inbox messages telegram customers" },
      { href: "/approvals", label: "Approvals", hint: "Requests waiting for your decision", icon: BellRing, keywords: "discount bank details approve decline", ownerOnly: true, badge: "approvals" },
      { href: "/orders", label: "Orders", hint: "Payments and deliveries", icon: ShoppingBag, keywords: "paid payment delivery receipt" },
      { href: "/followups", label: "Follow-ups", hint: "Scheduled reminder messages", icon: CalendarClock, keywords: "nudge reminder birthday thank you" },
      { href: "/reports", label: "Reports", hint: "Sales and questions over time", icon: BarChart3, keywords: "revenue analytics stats" },
    ],
  },
  {
    group: "Assistant",
    items: [
      { href: "/knowledge", label: "Teach the AI", hint: "Shop info, policies and FAQs", icon: BookOpenText, keywords: "knowledge faq policies delivery payment hours address" },
      { href: "/ai-settings", label: "AI settings & test", hint: "Tone, hours, limits and a test chat", icon: Bot, keywords: "bot tone discount test chat" },
    ],
  },
  {
    group: "Account",
    items: [
      { href: "/settings", label: "Settings", hint: "Business, bank details, team, password", icon: Settings, keywords: "business delivery fees bank team password 2fa ai api key groq openrouter" },
      { href: "/logs", label: "Audit & errors", hint: "Who changed what, and errors", icon: ScrollText, keywords: "audit errors history", ownerOnly: true },
    ],
  },
];

export const ALL_NAV = NAV.flatMap((g) => g.items);

export function isActive(pathname: string, href: string) {
  return href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(href + "/");
}
