"use client";

import AdminLoadingSkeleton from "../../components/admin-loading-skeleton";
import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";
import { announcementCategories, type Announcement } from "../../lib/announcements";
import { apiFetch, apiUrl } from "../../lib/api";

const field = "mt-1 block w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 focus:border-teal-600 focus:outline-2 focus:outline-teal-600";
const secondary = "rounded-lg border border-slate-200 px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50";
const images = "image/png,image/jpeg,image/webp";

export default function AdminAnnouncementsPage() {
  const [posts, setPosts] = useState<Announcement[]>([]);
  const [selected, setSelected] = useState<Announcement | null>(null);
  const [revision, setRevision] = useState(0);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    let active = true;
    apiFetch<{ items: Announcement[] }>("/api/admin/announcements")
      .then(({ items }) => { if (active) setPosts(items); })
      .catch((requestError: Error) => { if (active) setError(requestError.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [revision]);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const data = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await apiFetch(selected ? `/api/admin/announcements/${selected.id}` : "/api/admin/announcements", {
        method: selected ? "PATCH" : "POST",
        body: data,
      });
      setSelected(null);
      setRevision(value => value + 1);
      setNotice(data.get("status") === "published" ? "Announcement published." : "Draft saved.");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "The announcement couldn’t be saved.");
    } finally {
      setBusy(false);
    }
  }

  async function remove(post: Announcement) {
    if (busy || !window.confirm(`Delete “${post.title}” and its files?`)) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await apiFetch(`/api/admin/announcements/${post.id}`, { method: "DELETE" });
      if (selected?.id === post.id) setSelected(null);
      setRevision(value => value + 1);
      setNotice("Announcement deleted.");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "The announcement couldn’t be deleted.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-7xl space-y-6 text-slate-900">
      <header className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-5 sm:p-7">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[#0C356A]">Announcements</h1>
          <p className="mt-1 text-sm text-slate-600">Publish news, system notices, and feature updates on the public portal.</p>
        </div>
        <Link href="/announcements/" className={secondary}>View public page</Link>
      </header>
      {error && <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-800">{error}</p>}
      {notice && <p role="status" className="rounded-xl border border-teal-200 bg-teal-50 p-3 text-sm text-teal-900">{notice}</p>}
      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
        <section className="min-w-0 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-lg font-bold text-[#0C356A]">{selected ? "Edit announcement" : "Create announcement"}</h2>
            {selected && <button type="button" disabled={busy} className={secondary} onClick={() => setSelected(null)}>Cancel edit</button>}
          </div>
          <form key={`${selected?.id ?? "new"}:${revision}`} className="mt-5 space-y-4" onSubmit={save}>
            <fieldset className="space-y-4" disabled={busy}>
              <label className="block text-sm font-semibold">Title
                <input className={field} name="title" required defaultValue={selected?.title} />
              </label>
              <div className="grid gap-4 sm:grid-cols-2">
                <label className="block text-sm font-semibold">Category
                  <select className={field} name="category" defaultValue={selected?.category ?? "news"}>
                    {Object.entries(announcementCategories).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                  </select>
                </label>
                <label className="block text-sm font-semibold">Visibility
                  <select className={field} name="status" defaultValue={selected?.published_at ? "published" : "draft"}>
                    <option value="draft">Draft</option>
                    <option value="published">Public</option>
                  </select>
                </label>
              </div>
              <label className="block text-sm font-semibold">Announcement date
                <input className={field} type="date" name="announcement_date" min="1000-01-01" max="9999-12-31"
                  defaultValue={selected?.announcement_date ?? new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Manila" }).format(new Date())}
                  required />
              </label>
              <label className="block text-sm font-semibold">Message
                <textarea className={field} name="body" required rows={6} defaultValue={selected?.body} />
              </label>
              <label className="block text-sm font-semibold">QR code image <span className="font-normal text-slate-600">(optional)</span>
                <input className={field} type="file" name="qr" accept={images} aria-describedby="announcement-file-help" />
              </label>
              <label className="block text-sm font-semibold">Attachments <span className="font-normal text-slate-600">(optional)</span>
                <input className={field} type="file" name="attachments[]" accept={`${images},application/pdf`} multiple aria-describedby="announcement-file-help" />
              </label>
              <p id="announcement-file-help" className="text-xs leading-5 text-slate-600">
                Add one QR image up to 2 MB and up to four attachments of 20 MB each. Images can be PNG, JPEG, or WebP. Attachments can also be PDF.
              </p>
              {!!selected?.files.length && (
                <fieldset className="space-y-2 rounded-xl border border-slate-200 p-3">
                  <legend className="px-1 text-sm font-semibold">Existing files</legend>
                  {selected.files.map(file => (
                    <div key={file.id} className="flex flex-wrap items-center justify-between gap-2 text-sm">
                      <a className="wrap-anywhere font-medium text-teal-800 underline" href={apiUrl(`/api/admin/announcements/files/${file.id}`)}>{file.filename}</a>
                      <label className="flex items-center gap-2 text-slate-600">
                        <input type="checkbox" name="remove_file" value={file.id} />
                        Remove <span className="sr-only">{file.filename}</span>
                      </label>
                    </div>
                  ))}
                </fieldset>
              )}
            </fieldset>
            <button type="submit" disabled={busy} className="min-h-11 rounded-xl bg-teal-800 px-4 text-sm font-semibold text-white hover:bg-teal-900 disabled:opacity-60">
              {busy ? "Working…" : "Save announcement"}
            </button>
          </form>
        </section>
        <section className="min-w-0 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6">
          <h2 className="text-lg font-bold text-[#0C356A]">Manage announcements</h2>
          {loading ? <AdminLoadingSkeleton label="Loading announcements…" className="p-4" />
            : posts.length === 0 ? <p className="mt-3 text-sm text-slate-600">No announcements yet.</p>
              : <ul className="mt-2 divide-y divide-slate-100">
                {posts.map(post => (
                  <li key={post.id} className="space-y-2 py-3">
                    <p className="text-xs font-semibold text-teal-800">{announcementCategories[post.category]} · {post.published_at ? "Public" : "Draft"}</p>
                    <p className="wrap-anywhere text-sm font-semibold">{post.title}</p>
                    <div className="flex flex-wrap gap-2">
                      <button type="button" disabled={busy} className={secondary} onClick={() => setSelected(post)} aria-label={`Edit ${post.title}`}>Edit</button>
                      <button type="button" disabled={busy} className={`${secondary} text-red-700`} onClick={() => remove(post)} aria-label={`Delete ${post.title}`}>Delete</button>
                    </div>
                  </li>
                ))}
              </ul>}
        </section>
      </div>
    </div>
  );
}
