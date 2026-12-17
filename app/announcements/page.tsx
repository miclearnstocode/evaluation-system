"use client";

import Image from "next/image";
import { useEffect, useRef, useState } from "react";
import PublicHeader from "../components/public-header";
import AuthBuilding from "../components/auth-building";
import { announcementCategories, type Announcement } from "../lib/announcements";
import { apiFetch, apiUrl } from "../lib/api";

const dates = new Intl.DateTimeFormat("en-PH", { dateStyle: "long", timeZone: "UTC" });

export default function AnnouncementsPage() {
  const [posts, setPosts] = useState<Announcement[] | null>(null);
  const [error, setError] = useState("");
  const [loadAttempt, setLoadAttempt] = useState(0);
  const [category, setCategory] = useState("all");
  const [selected, setSelected] = useState<Announcement | null>(null);
  const details = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = details.current;
    if (selected && dialog && !dialog.open) {
      dialog.scrollTop = 0;
      dialog.showModal();
    }
  }, [selected]);

  useEffect(() => {
    const controller = new AbortController();
    apiFetch<{ items: Announcement[] }>("/api/announcements", { signal: controller.signal, cache: "default" })
      .then(({ items }) => setPosts(items))
      .catch(() => {
        if (!controller.signal.aborted) setError("Announcements couldn’t be loaded. Please try again.");
      });
    return () => controller.abort();
  }, [loadAttempt]);

  const visiblePosts = posts?.filter(post => category === "all" || post.category === category);

  return (
    <main className="relative isolate min-h-screen bg-linear-to-br from-slate-50 via-white to-teal-50/40 text-slate-900">
      <AuthBuilding />
      <PublicHeader current="/announcements/" />

      <div className="mx-auto max-w-5xl space-y-6 px-4 py-6 sm:px-6 sm:py-10">
        <section className="rounded-3xl bg-linear-to-br from-capsu-banner-start to-capsu-banner-end p-6 text-white shadow-sm sm:p-9">
          <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">Announcements</h1>
          <p className="mt-2 text-sm leading-6 text-teal-50 sm:text-base">News, system notices, and feature updates.</p>
        </section>

        {error ? <div className="space-y-2 rounded-xl border border-red-200 bg-white p-4 text-red-800"><p role="alert">{error}</p><button type="button" className="text-sm font-semibold text-capsu-blue underline"
                onClick={() => { setError(""); setLoadAttempt((attempt) => attempt + 1); }}>
                Try again
              </button></div>
          : posts === null ? <p role="status" className="text-sm text-slate-600">Loading announcements…</p>
            : <>
              {posts.length > 0 && (
                <div className="flex flex-wrap gap-2" aria-label="Filter by category">
                  {Object.entries({ all: "All announcements", ...announcementCategories }).map(([key, label]) => (
                    <button key={key} type="button" aria-pressed={category === key} onClick={() => setCategory(key)}
                      className={`min-h-10 rounded-full border px-4 text-sm font-semibold transition ${category === key ? "border-teal-800 bg-teal-800 text-white" : "border-slate-200 bg-white text-slate-700 hover:border-teal-400"}`}>
                      {label}
                    </button>
                  ))}
                </div>
              )}
              {visiblePosts?.length === 0 && <p className="rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-600">No announcements in this category yet.</p>}
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {visiblePosts?.map(post => (
                  <article key={post.id} className="group relative flex min-w-0 flex-col overflow-hidden rounded-2xl border border-slate-200 border-t-4 border-t-teal-600 bg-white p-5 shadow-sm transition hover:border-teal-400 hover:shadow-md focus-within:ring-2 focus-within:ring-teal-600">
                    <div className="flex flex-wrap items-center gap-2 text-xs">
                      <span className="rounded-full bg-teal-50 px-2.5 py-1 font-semibold text-teal-900">{announcementCategories[post.category]}</span>
                      {post.announcement_date && <time dateTime={post.announcement_date} className="text-slate-600">{dates.format(new Date(post.announcement_date))}</time>}
                    </div>
                    <h2 className="mt-3 line-clamp-2 wrap-anywhere text-lg font-bold tracking-tight text-[#0C356A]">{post.title}</h2>
                    <p className="mt-2 line-clamp-3 wrap-anywhere text-sm leading-6 text-slate-700">{post.body}</p>
                    <div className="mt-auto flex flex-wrap items-center justify-between gap-2 pt-5 text-sm">
                      <button type="button" aria-haspopup="dialog" aria-label={`Read announcement: ${post.title}`}
                        onClick={() => setSelected(post)}
                        className="font-semibold text-teal-800 after:absolute after:inset-0 focus-visible:outline-none group-hover:underline">
                        Read announcement <span aria-hidden="true">→</span>
                      </button>
                      {post.files.length > 0 && <span className="text-xs text-slate-600">{post.files.length} {post.files.length === 1 ? "file" : "files"}</span>}
                    </div>
                  </article>
                ))}
              </div>
            </>}
      </div>
      <dialog ref={details} aria-labelledby="announcement-detail-title" onClose={() => setSelected(null)}
        className="m-auto max-h-[85dvh] w-[calc(100%-2rem)] max-w-2xl overflow-y-auto overscroll-contain rounded-2xl border border-slate-200 bg-white p-5 text-slate-900 shadow-2xl backdrop:bg-slate-950/50 sm:p-8">
        <div className="mb-4 flex justify-end">
          <button type="button" onClick={() => details.current?.close()} className="rounded-lg border border-slate-200 px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50">Close</button>
        </div>
        {selected && (
          <article>
            <div className="flex flex-wrap items-center gap-3 text-xs">
              <span className="rounded-full bg-teal-50 px-3 py-1 font-semibold text-teal-900">{announcementCategories[selected.category]}</span>
              {selected.announcement_date && <time dateTime={selected.announcement_date} className="text-slate-600">{dates.format(new Date(selected.announcement_date))}</time>}
            </div>
            <h2 id="announcement-detail-title" className="mt-3 wrap-anywhere text-2xl font-bold tracking-tight text-[#0C356A] sm:text-3xl">{selected.title}</h2>
            <p className="mt-4 wrap-anywhere whitespace-pre-wrap text-sm leading-7 text-slate-700">{selected.body}</p>
            {selected.files.length > 0 && (
              <div className="mt-5 space-y-4 border-t border-slate-100 pt-4">
                {selected.files.map(file => {
                  const url = apiUrl(`/api/announcements/files/${file.id}`);
                  const previewUrl = `${url}?preview=1`;
                  const pdf = file.media_type === "application/pdf" || (!file.media_type && /\.pdf$/i.test(file.filename));
                  const image = file.kind === "qr" || file.media_type?.startsWith("image/")
                    || (!file.media_type && /\.(png|jpe?g|webp)$/i.test(file.filename));
                  return (
                    <figure key={file.id} className="space-y-3 rounded-xl border border-slate-200 p-3">
                      <figcaption className="wrap-anywhere text-sm font-semibold text-slate-700">{file.filename}</figcaption>
                      {image && (
                        <a href={previewUrl} target="_blank" rel="noreferrer" className="block w-fit max-w-full"
                          aria-label={`Open image ${file.filename}`}>
                          <Image src={previewUrl} alt={file.kind === "qr" ? `QR code for ${selected.title}` : file.filename}
                            width={file.kind === "qr" ? 160 : 960} height={file.kind === "qr" ? 160 : 640}
                            loading="lazy" unoptimized
                            className={file.kind === "qr" ? "size-40 max-w-full object-contain" : "h-auto max-h-96 w-auto max-w-full rounded-lg object-contain"} />
                        </a>
                      )}
                      {pdf && (
                        <iframe src={previewUrl} title={`PDF preview of ${file.filename}`} loading="lazy"
                          className="h-[min(55dvh,32rem)] w-full rounded-lg border border-slate-200 bg-slate-50" />
                      )}
                      {file.kind !== "qr" && (
                        <a href={url} className="inline-block max-w-full wrap-anywhere rounded-lg border border-teal-100 bg-teal-50 px-3 py-2 text-sm font-semibold text-teal-900 hover:bg-teal-100">
                          Download {file.filename}
                        </a>
                      )}
                    </figure>
                  );
                })}
              </div>
            )}
          </article>
        )}
      </dialog>
    </main>
  );
}
