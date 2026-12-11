"use client";

import Image from "next/image";
import Link from "next/link";
import { useEffect, useState } from "react";
import AuthBuilding from "../components/auth-building";
import { announcementCategories, type Announcement } from "../lib/announcements";
import { apiFetch, apiUrl } from "../lib/api";

const dates = new Intl.DateTimeFormat("en-PH", { dateStyle: "long", timeZone: "Asia/Manila" });

export default function AnnouncementsPage() {
  const [posts, setPosts] = useState<Announcement[] | null>(null);
  const [error, setError] = useState("");
  const [category, setCategory] = useState("all");

  useEffect(() => {
    const controller = new AbortController();
    apiFetch<{ items: Announcement[] }>("/api/announcements", { signal: controller.signal })
      .then(({ items }) => setPosts(items))
      .catch(() => {
        if (!controller.signal.aborted) setError("Announcements couldn’t be loaded. Please try again.");
      });
    return () => controller.abort();
  }, []);

  const visiblePosts = posts?.filter(post => category === "all" || post.category === category);

  return (
    <main className="relative isolate min-h-screen bg-linear-to-br from-slate-50 via-white to-teal-50/40 text-slate-900">
      <AuthBuilding />
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3 px-4 py-4 sm:px-6">
          <Link href="/" className="flex items-center gap-3 text-sm font-semibold text-[#1F3A5F]">
            <Image src="/capsu-logo.png" alt="" width={40} height={40} className="size-10 object-contain" />
            CAPSU Evaluation System
          </Link>
          <Link href="/" className="rounded-lg border border-slate-200 px-3 py-2 text-sm font-semibold text-teal-900 hover:bg-teal-50">Sign in</Link>
        </div>
      </header>

      <div className="mx-auto max-w-5xl space-y-6 px-4 py-6 sm:px-6 sm:py-10">
        <section className="rounded-3xl bg-linear-to-br from-[#15324C] to-[#0C645C] p-6 text-white shadow-sm sm:p-9">
          <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">Announcements</h1>
          <p className="mt-2 text-sm leading-6 text-teal-50 sm:text-base">News, system notices, and updates to the CAPSU Evaluation System.</p>
        </section>

        {error ? <p role="alert" className="rounded-xl border border-red-200 bg-white p-4 text-red-800">{error}</p>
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
              <div className="space-y-4">
                {visiblePosts?.map(post => (
                  <article key={post.id} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-7">
                    <div className="flex flex-wrap items-center gap-3 text-xs">
                      <span className="rounded-full bg-teal-50 px-3 py-1 font-semibold text-teal-900">{announcementCategories[post.category]}</span>
                      {post.published_at && <time dateTime={post.published_at} className="text-slate-600">{dates.format(new Date(post.published_at))}</time>}
                    </div>
                    <h2 className="mt-3 wrap-anywhere text-xl font-bold tracking-tight text-[#15324C] sm:text-2xl">{post.title}</h2>
                    <p className="mt-3 wrap-anywhere whitespace-pre-wrap text-sm leading-7 text-slate-700">{post.body}</p>
                    {post.files.length > 0 && (
                      <div className="mt-5 flex flex-wrap items-start gap-3 border-t border-slate-100 pt-4">
                        {post.files.map(file => {
                          const url = apiUrl(`/api/announcements/files/${file.id}`);
                          return file.kind === "qr" ? (
                            <figure key={file.id} className="rounded-xl border border-slate-200 p-3">
                              <a href={url} aria-label={`Open QR code for ${post.title}`}>
                                <Image src={url} alt={`QR code for ${post.title}`} width={160} height={160} unoptimized className="aspect-square w-40 max-w-full object-contain" />
                              </a>
                              <figcaption className="mt-2 text-center text-xs font-medium text-slate-600">Open QR code</figcaption>
                            </figure>
                          ) : (
                            <a key={file.id} href={url} className="max-w-full wrap-anywhere rounded-lg border border-teal-100 bg-teal-50 px-3 py-2 text-sm font-semibold text-teal-900 hover:bg-teal-100">
                              Download {file.filename}
                            </a>
                          );
                        })}
                      </div>
                    )}
                  </article>
                ))}
              </div>
            </>}
      </div>
    </main>
  );
}
