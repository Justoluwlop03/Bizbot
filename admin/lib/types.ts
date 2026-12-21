export type User = { id: number; name: string; email: string; role: "owner" | "staff"; totp_enabled: boolean; active: boolean; last_login: string | null };

export type PriceQuote = {
  product_id: number | null; mode: string; available: boolean; total: number | null; regular_price: number | null;
  sale_active: boolean; sale_price: number | null; sale_ends: string | null; weight_g: number | null; karat: string | null;
  rate_per_gram: number | null; gold_value: number | null; workmanship: number | null; rounding: number;
  reason: string | null; explanation: string;
};

export type Photo = { id: number; url: string; position: number };

export type Product = {
  id: number; name: string; category: string; karat: string; weight_g: number | null; size: string | null; stones: string | null;
  pricing_mode: "calculated" | "fixed" | "on_request"; workmanship_fee: number; fixed_price: number | null; sale_price: number | null;
  sale_start: string | null; sale_end: string | null; floor_price: number | null; stock_qty: number; in_stock: boolean;
  public_description: string; ai_notes: string; tags: string[]; archived: boolean; photos: Photo[]; price: PriceQuote; updated_at: string | null;
};

export type Customer = {
  id: number; telegram_id: number; name: string | null; username: string | null; phone: string | null; stage: string; budget: number | null;
  preferred_karat: string | null; birthday: string | null; anniversary: string | null; ai_paused: boolean; opted_out: boolean; is_test: boolean;
  last_message_at: string | null; created_at: string; display_name: string; business: boolean;
  notes?: { text: string; at: string; by: string }[];
  last_message?: { text: string; sender: string } | null;
};

export type Msg = { id: number; direction: "in" | "out"; sender: "customer" | "ai" | "human" | "system"; text: string; photo_urls: string[]; audio_url?: string | null; created_at: string };

export type OrderItem = { id: number; product_id: number | null; name: string; quantity: number; unit_price: number; breakdown: Partial<PriceQuote> };
export type Order = {
  id: number; customer_id: number; customer: string; status: string; subtotal: number; discount: number; delivery_fee: number; total: number;
  full_payment: boolean; delivery_method: string; address: string | null; notes: string | null; bank_details_sent: boolean;
  paid_at: string | null; delivered_at: string | null; created_at: string; items: OrderItem[];
};

export type Approval = {
  id: number; type: string; type_label: string; customer_id: number; customer: string; is_test: boolean; order_id: number | null;
  order_total: number | null; details: string; amount: number | null; status: string; decided_by: string | null; decided_at: string | null; created_at: string;
};

export type FollowUp = { id: number; customer_id: number; customer: string; send_at: string; reason: string; message: string; sent: boolean; cancelled: boolean; sent_at: string | null };

export type Settings = Record<string, unknown> & {
  business_name: string; karats: string[]; categories: string[]; bot_name: string; tone: "friendly" | "formal"; reply_in_pidgin: boolean;
  max_discount_pct: number; human_order_threshold: number; rate_change_warn_pct: number; price_rounding: number;
  followup_nudge_days: number[]; max_followups: number; thank_you_days: number; birthday_days_before: number;
  business_hours: { open: string; close: string; days: number[] }; after_hours_message: string; delivery_fees: Record<string, number>;
  pickup_available: boolean; rates_reminder_hour: number; daily_summary_hour: number; max_photos: number; bank_details_set: boolean;
  open_24_7: boolean; voice_notes: boolean; voice_replies: boolean; voice_name: string; voice_max_seconds: number;
};
