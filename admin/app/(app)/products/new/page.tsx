"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import ProductForm from "@/components/ProductForm";
import { PageHeader } from "@/components/ui";

export default function NewProductPage() {
  return (
    <div>
      <Link href="/products" className="mb-4 inline-flex items-center gap-1.5 text-sm text-white/50 transition hover:text-white"><ArrowLeft className="size-4" /> Products</Link>
      <PageHeader eyebrow="New" title="Add a product" subtitle="Pick a pricing mode and watch the live preview: that's exactly what the bot will tell customers today." />
      <ProductForm />
    </div>
  );
}
