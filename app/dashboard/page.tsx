import { redirect } from 'next/navigation'
import { createClient } from '@/lib/supabase/server'

export default async function DashboardPage() {
    const supabase = await createClient()

    const {
        data: { user },
    } = await supabase.auth.getUser()

    if (!user) {
        redirect('/login')
    }

    const { data: profile } = await supabase
        .from('profiles')
        .select('*')
        .eq('id', user.id)
        .single()

    async function signOut() {
        'use server'
        const supabase = await createClient()
        await supabase.auth.signOut()
        redirect('/login')
    }

    const role = profile?.role ?? 'customer'

    return (
        <main className="min-h-screen bg-slate-50 p-8">
            <div className="mx-auto max-w-4xl">
                <div className="flex items-center justify-between rounded-2xl bg-white p-6 shadow-sm border border-slate-200">
                    <div>
                        <span className="inline-block rounded-full bg-slate-900 px-3 py-1 text-xs font-semibold uppercase tracking-wide text-white">
                            {role}
                        </span>
                        <h1 className="mt-2 text-2xl font-bold text-slate-900">
                            Welcome, {profile?.full_name || user.email}
                        </h1>
                        <p className="text-sm text-slate-500">{user.email}</p>
                    </div>

                    <form action={signOut}>
                        <button
                            type="submit"
                            className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100"
                        >
                            Sign Out
                        </button>
                    </form>
                </div>

                <div className="mt-6 rounded-2xl bg-white p-6 shadow-sm border border-slate-200">
                    {role === 'merchant' ? (
                        <div>
                            <h2 className="text-lg font-semibold text-slate-900">Merchant Operations</h2>
                            <p className="mt-1 text-sm text-slate-600">
                                Manage your venues, services, staff availability, and incoming reservations.
                            </p>
                        </div>
                    ) : (
                        <div>
                            <h2 className="text-lg font-semibold text-slate-900">Your Bookings</h2>
                            <p className="mt-1 text-sm text-slate-600">
                                You have no upcoming bookings yet. Browse venues on the homepage to book your first slot.
                            </p>
                        </div>
                    )}
                </div>
            </div>
        </main>
    )
}