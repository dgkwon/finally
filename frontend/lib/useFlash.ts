"use client";
import { useEffect, useRef, useState } from "react";

export const FLASH_MS = 500;

/** "up"/"down" for ~500 ms whenever the price differs from the last value received.
 *  Not driven by `direction`, since Massive mode re-sends unchanged prices. */
export function useFlash(price: number | null | undefined): "" | "up" | "down" {
  const prev = useRef(price);
  const [flash, setFlash] = useState<"" | "up" | "down">("");
  useEffect(() => {
    const before = prev.current;
    prev.current = price;
    if (price == null || before == null || price === before) return;
    setFlash(price > before ? "up" : "down");
    const t = setTimeout(() => setFlash(""), FLASH_MS);
    return () => clearTimeout(t);
  }, [price]);
  return flash;
}
