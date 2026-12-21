"use client";

import { ArrowDown, ArrowUp, CheckCircle2, KeyRound, Plus, RefreshCw, Trash2, Zap } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import useSWR from "swr";
import { Badge, Button, Card, cn, Field, Input, Select, Switch } from "@/components/ui";
import { api, ApiError } from "@/lib/api";

type AiKey = {
  id: string; provider: "groq" | "openrouter" | "anthropic"; provider_name: string; label: string; masked: string;
  enabled: boolean; source: "dashboard" | "env"; state: "ok" | "unused" | "rate_limited" | "no_credit" | "invalid" | "paused";
  detail: string; retry_at: number | null; added_at: number | null;
};
type KeysResponse = { keys: AiKey[]; active_id: string | null; providers: Record<string, string> };

const WHERE: Record<string, { url: string; hint: string; placeholder: string }> = {
  groq: { url: "https://console.groq.com/keys", hint: "Free. console.groq.com → API Keys → Create API Key", placeholder: "gsk_…" },
  openrouter: { url: "https://openrouter.ai/settings/keys", hint: "openrouter.ai → Keys → Create key", placeholder: "sk-or-…" },
  anthropic: { url: "https://console.anthropic.com/settings/keys", hint: "Paid. console.anthropic.com → API keys", placeholder: "sk-ant-…" },
};

const STATE: Record<AiKey["state"], { label: string; cls: string }> = {
  ok: { label: "Working", cls: "bg-emerald-500/15 text-emerald-300" },
  unused: { label: "Ready", cls: "bg-white/10 text-white/70" },
  rate_limited: { label: "Used up for now", cls: "bg-amber-500/15 text-amber-300" },
  no_credit: { label: "Out of credit", cls: "bg-amber-500/15 text-amber-300" },
  invalid: { label: "Rejected", cls: "bg-red-500/15 text-red-300" },
  paused: { label: "Paused", cls: "bg-white/5 text-white/40" },
};

function retryText(at: number | null) {
  if (!at) return "";
  const mins = Math.max(1, Math.round((at * 1000 - Date.now()) / 60000));
  return mins >= 60 ? ` · retried in about ${Math.round(mins / 60)}h` : ` · retried in about ${mins} min`;
}

export function AiKeysTab() {
  const { data, mutate } = useSWR<KeysResponse>("/api/ai-keys", { refreshInterval: 15000 });
  const [provider, setProvider] = useState<AiKey["provider"]>("groq");
  const [secret, setSecret] = useState("");
  const [label, setLabel] = useState("");
  const [busy, setBusy] = useState(false);
  const [working, setWorking] = useState<string | null>(null);

  async function add() {
    setBusy(true);
    try {
      const r = await api<{ message: string }>("/api/ai-keys", { method: "POST", json: { provider, key: secret, label, position: "first" } });
      toast.success(`Key added and in use now. ${r.message}.`);
      setSecret("");
      setLabel("");
      mutate();
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Couldn't add the key");
    } finally {
      setBusy(false);
    }
  }

  async function act(k: AiKey, fn: () => Promise<unknown>, ok?: string) {
    setWorking(k.id);
    try {
      await fn();
      if (ok) toast.success(ok);
      mutate();
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Failed");
    } finally {
      setWorking(null);
    }
  }

  const keys = data?.keys ?? [];
  const allDown = keys.length > 0 && !data?.active_id;

  return (
    <div className="grid gap-6 xl:grid-cols-[1fr_1.1fr]">
      <Card className="h-fit p-6">
        <div className="mb-5 flex items-center gap-3">
          <div className="grid size-11 place-items-center rounded-xl bg-gold text-ink-950"><KeyRound className="size-5" /></div>
          <div>
            <p className="text-[15px] font-semibold text-white">Add an AI key</p>
            <p className="text-sm text-white/45">When a key runs out, paste a new one here. It&apos;s checked, then used straight away. No restart needed.</p>
          </div>
        </div>
        <div className="space-y-3">
          <Field label="Provider" hint={<a className="underline decoration-white/30 hover:text-white" href={WHERE[provider].url} target="_blank" rel="noreferrer">{WHERE[provider].hint}</a>}>
            <Select value={provider} onChange={(e) => setProvider(e.target.value as AiKey["provider"])}>
              <option value="groq">Groq (free, fast)</option>
              <option value="openrouter">OpenRouter</option>
              <option value="anthropic">Anthropic (Claude)</option>
            </Select>
          </Field>
          <Field label="API key">
            <Input type="password" autoComplete="off" spellCheck={false} value={secret} onChange={(e) => setSecret(e.target.value)} placeholder={WHERE[provider].placeholder} />
          </Field>
          <Field label="Name (optional)" hint="So you can tell keys apart, e.g. 'Groq – Tolu's account'">
            <Input value={label} maxLength={60} onChange={(e) => setLabel(e.target.value)} />
          </Field>
          <Button loading={busy} disabled={secret.trim().length < 10} onClick={add} icon={<Plus className="size-4" />}>Check & add key</Button>
        </div>
        <p className="mt-5 text-xs leading-relaxed text-white/40">
          Keys are stored encrypted and only ever shown as their first and last four characters. The bot uses the first working key in the list.
          If it&apos;s used up, the next one answers and the used-up key is tried again once its limit resets.
          Tip: a new key from the <em>same</em> Groq account shares that account&apos;s daily limit. Use a key from a different account to get fresh limits.
        </p>
      </Card>

      <Card className="p-0">
        <div className="flex items-center justify-between border-b border-white/[0.06] px-5 py-4">
          <div>
            <p className="text-[15px] font-semibold text-white">Your keys</p>
            <p className="text-xs text-white/45">Tried from top to bottom</p>
          </div>
          <Button size="sm" variant="ghost" onClick={() => mutate()} icon={<RefreshCw className="size-3.5" />}>Refresh</Button>
        </div>
        {allDown && (
          <div className="border-b border-amber-500/20 bg-amber-500/10 px-5 py-3 text-sm text-amber-200">
            Every key is used up or rejected, so customers are getting a holding message. Add a new key on the left.
          </div>
        )}
        {keys.length === 0 ? (
          <div className="px-5 py-12 text-center text-sm text-white/45">No keys yet. Add one on the left to switch the bot on.</div>
        ) : (
          <ul className="divide-y divide-white/[0.06]">
            {keys.map((k, i) => {
              const st = STATE[k.state] ?? STATE.unused;
              const dash = k.source === "dashboard";
              const dashCount = keys.filter((x) => x.source === "dashboard").length;
              return (
                <li key={k.id} className="flex flex-wrap items-center gap-3 px-5 py-4">
                  <span className="w-5 text-center text-xs tabular-nums text-white/35">{i + 1}</span>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-medium text-white">{k.label || k.provider_name}</span>
                      <code className="rounded bg-white/5 px-1.5 py-0.5 text-[11px] text-white/55">{k.masked}</code>
                      {data?.active_id === k.id && <Badge className="bg-gold text-ink-950"><Zap className="mr-1 inline size-3" />In use</Badge>}
                      <Badge className={st.cls}>{st.label}</Badge>
                    </div>
                    <p className="mt-0.5 text-xs text-white/40">
                      {k.provider_name}{k.source === "env" ? " · from the .env file (edit it there)" : ""}
                      {k.detail ? ` · ${k.detail}` : ""}{k.state === "rate_limited" || k.state === "no_credit" ? retryText(k.retry_at) : ""}
                    </p>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <Button size="sm" variant="ghost" loading={working === k.id} title="Check this key now"
                      onClick={() => act(k, async () => { const r = await api<{ ok: boolean; message: string }>(`/api/ai-keys/${k.id}/test`, { method: "POST" }); (r.ok ? toast.success : toast.error)(r.message); })}
                      icon={<CheckCircle2 className="size-3.5" />}>Test</Button>
                    {dash && (
                      <>
                        <button type="button" disabled={i === 0} title="Move up" onClick={() => act(k, () => api(`/api/ai-keys/${k.id}`, { method: "PATCH", json: { move: "up" } }))}
                          className="grid size-8 place-items-center rounded-lg text-white/50 hover:bg-white/5 hover:text-white disabled:opacity-25"><ArrowUp className="size-3.5" /></button>
                        <button type="button" disabled={i >= dashCount - 1} title="Move down" onClick={() => act(k, () => api(`/api/ai-keys/${k.id}`, { method: "PATCH", json: { move: "down" } }))}
                          className="grid size-8 place-items-center rounded-lg text-white/50 hover:bg-white/5 hover:text-white disabled:opacity-25"><ArrowDown className="size-3.5" /></button>
                        <Switch size="sm" checked={k.enabled} onChange={(v) => act(k, () => api(`/api/ai-keys/${k.id}`, { method: "PATCH", json: { enabled: v } }), v ? "Key switched on" : "Key paused")} />
                        <button type="button" title="Delete key"
                          onClick={() => { if (confirm(`Delete ${k.label || k.provider_name} (${k.masked})?`)) act(k, () => api(`/api/ai-keys/${k.id}`, { method: "DELETE" }), "Key deleted"); }}
                          className={cn("grid size-8 place-items-center rounded-lg text-white/40 hover:bg-red-500/10 hover:text-red-300")}><Trash2 className="size-3.5" /></button>
                      </>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </Card>
    </div>
  );
}
