"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { ApiError, apiFetch } from "@/lib/api";

/** Loads one Academy address; sends a signed-out visitor to the sign-in page. */
export function useAcademy<T>(path: string) {
  const router = useRouter();
  const [loaded, setLoaded] = useState<{ path: string; data?: T; error?: string }>();
  const load = useCallback(() => apiFetch<T>(path)
    .then((data) => setLoaded({ path, data }))
    .catch((reason) => {
      if (reason instanceof ApiError && reason.status === 401) router.replace("/login");
      else setLoaded({ path, error: (reason as Error).message });
    }), [path, router]);
  useEffect(() => { load(); }, [load]);
  // What was loaded for another address is not shown for this one.
  const current = loaded?.path === path ? loaded : undefined;
  return { data: current?.data, error: current?.error, reload: load };
}
