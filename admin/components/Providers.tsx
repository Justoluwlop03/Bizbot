"use client";

import { MotionConfig } from "framer-motion";
import type { ReactNode } from "react";
import { Toaster } from "sonner";
import { SWRConfig } from "swr";
import { fetcher } from "@/lib/api";

export default function Providers({ children }: { children: ReactNode }) {
  return (
    <MotionConfig reducedMotion="user">
      <SWRConfig value={{ fetcher, revalidateOnFocus: true, dedupingInterval: 1500, keepPreviousData: true, shouldRetryOnError: false }}>
        {children}
        <Toaster
          theme="dark"
          position="top-center"
          richColors
          toastOptions={{ className: "!rounded-lg !border !border-white/10 !bg-ink-800 !text-white" }}
        />
      </SWRConfig>
    </MotionConfig>
  );
}
