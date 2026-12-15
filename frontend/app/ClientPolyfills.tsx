"use client";
import { useEffect } from "react";
export function ClientPolyfills() { useEffect(() => { const c = globalThis.crypto as Crypto & { randomUUID?: () => string }; if (c && !c.randomUUID) c.randomUUID = (() => "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (k) => { const r = (Math.random() * 16) | 0; return (k === "x" ? r : (r & 3) | 8).toString(16); })) as Crypto["randomUUID"]; }, []); return null; }
