"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import useSWR from "swr";
import ProductForm from "@/components/ProductForm";
import { PageHeader, Skeleton } from "@/components/ui";
import type { Product } from "@/lib/types";

export default function EditProductPage() {
  const { id } = useParams<{ id: string }>();
  const { data, mutate } = useSWR<Product>(`/api/products/${id}`);
  return (
    <div>
      <Link href="/products" className="mb-4 inline-flex items-center gap-1.5 text-sm text-white/50 transition hover:text-white"><ArrowLeft className="size-4" /> Products</Link>
      {data ? (
        <>
          <PageHeader eyebrow={`Product #${data.id}`} title={data.name} />
          <ProductForm key={data.id} product={data} onSaved={(p) => mutate(p, { revalidate: false })} />
        </>
      ) : (
        <div className="space-y-4"><Skeleton className="h-12 w-72" /><Skeleton className="h-96" /></div>
      )}
    </div>
  );
}
