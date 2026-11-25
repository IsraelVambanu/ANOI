import { useEffect, useState } from "react";
import { anoiGet } from "@/api/anoi";
export function useAnoi<T>(path: string) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    const controller = new AbortController(); setLoading(true); setError("");
    anoiGet<T>(path, controller.signal).then(setData).catch(e => { if (e.name !== "AbortError") setError(e.message || "Erro ao carregar dados."); }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [path]);
  return { data, error, loading };
}
