"use client";

import { useEffect, useState } from "react";
import { apiGet } from "@/lib/api";

type Health = {
    status: string;
    db_configured?: boolean;
    airports_loaded?: number;
    reviews_loaded?: number;
};

export default function AdminPage() {
    const [health, setHealth] = useState<Health | null>(null);
    const [err, setErr] = useState("");

    useEffect(() => {
        apiGet<Health>("/health")
            .then(setHealth)
            .catch((e: Error) => setErr(e.message));
    }, []);

    return (
        <main style={{ maxWidth: 760, margin: "28px auto", paddingInline: 20 }}>
            <h1>Super Admin Panel</h1>
            {err && <p style={{ color: "#b91c1c" }}>{err}</p>}
            {health && (
                <pre style={{ background: "#0f172a", color: "#e2e8f0", padding: 16, borderRadius: 10 }}>
                    {JSON.stringify(health, null, 2)}
                </pre>
            )}
        </main>
    );
}