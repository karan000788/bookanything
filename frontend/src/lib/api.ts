export const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

export function formatMinorUnits(amountMinor: number, currency = "INR", locale = "en-IN"): string {
    return new Intl.NumberFormat(locale, {
        style: "currency",
        currency,
        maximumFractionDigits: 2,
    }).format(amountMinor / 100);
}

export async function apiGet<T>(path: string): Promise<T> {
    const res = await fetch(`${API_URL}${path}`, { cache: "no-store" });
    if (!res.ok) {
        throw new Error(`GET ${path} failed (${res.status})`);
    }
    return res.json() as Promise<T>;
}

export async function apiPost<T>(path: string, body: unknown, headers?: Record<string, string>): Promise<T> {
    const res = await fetch(`${API_URL}${path}`, {
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            ...(headers || {}),
        },
        body: JSON.stringify(body),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
        const detail =
            typeof data?.detail === "string"
                ? data.detail
                : data?.detail?.message || `POST ${path} failed (${res.status})`;
        throw new Error(detail);
    }
    return data as T;
}