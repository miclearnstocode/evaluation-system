"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { apiFetch } from "../lib/api";

type GoogleConfig = { client_id: string; nonce: string };
export type GoogleProfile = {
  status: "profile_required";
  email: string;
  first_name: string;
  last_name: string;
};
type GoogleIdentity = {
  initialize: (options: {
    client_id: string;
    nonce: string;
    callback: (response: { credential: string }) => void;
  }) => void;
  renderButton: (element: HTMLElement, options: { theme: string; size: string; text: string; locale: string; width: number }) => void;
};
function googleIdentity() {
  return (window as Window & { google?: { accounts?: { id?: GoogleIdentity } } }).google?.accounts?.id;
}

type GoogleResponse = { status: "authenticated" } | GoogleProfile;

export default function GoogleSignIn({ onProfile, onAuthenticated, resumeRegistration = false }: {
  onProfile: (profile: GoogleProfile) => void;
  onAuthenticated?: () => void;
  resumeRegistration?: boolean;
}) {
  const router = useRouter();
  const googleButton = useRef<HTMLDivElement>(null);
  const [googleConfig, setGoogleConfig] = useState<GoogleConfig | null>(null);
  const [googleReady, setGoogleReady] = useState(false);
  const [googleError, setGoogleError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    apiFetch<GoogleConfig | { client_id: null } | { profile: GoogleProfile }>(resumeRegistration ? "/api/auth/google/config?resume_registration=1" : "/api/auth/google/config", { signal: controller.signal })
      .then(config => {
        if (controller.signal.aborted) return;
        if ("profile" in config) onProfile(config.profile);
        else if (config.client_id) setGoogleConfig(config);
        else setGoogleError("Google sign-in is currently unavailable.");
      })
      .catch(() => { if (!controller.signal.aborted) setGoogleError("Google sign-in is temporarily unavailable."); });
    return () => controller.abort();
  }, [onProfile, resumeRegistration]);

  useEffect(() => {
    if (!googleConfig) return;
    let script: HTMLScriptElement | undefined;
    let retry: ReturnType<typeof setTimeout> | undefined;
    let delay = 1000;

    function load() {
      if (googleIdentity()) {
        setGoogleReady(true);
        return;
      }
      const attempt = document.createElement("script");
      attempt.src = "https://accounts.google.com/gsi/client?hl=en";
      attempt.async = true;
      const afterLoad = () => {
        if (googleIdentity()) {
          setGoogleReady(true);
        } else {
          attempt.remove();
          retry = setTimeout(load, delay);
          delay = Math.min(delay * 2, 10000);
        }
      };
      attempt.onload = afterLoad;
      attempt.onerror = afterLoad;
      script = attempt;
      document.head.appendChild(attempt);
    }

    load();
    return () => {
      clearTimeout(retry);
      if (script) {
        script.onload = null;
        script.onerror = null;
        script.remove();
      }
    };
  }, [googleConfig]);

  useEffect(() => {
    const identity = googleIdentity();
    const button = googleButton.current;
    if (!googleReady || !googleConfig || !identity || !button) return;
    let active = true;
    identity.initialize({
      ...googleConfig,
      callback: async ({ credential }) => {
        setGoogleError("");
        try {
          const result = await apiFetch<GoogleResponse>("/api/auth/google", {
            method: "POST",
            body: JSON.stringify({ credential }),
          });
          if (!active) return;
          if (result.status === "authenticated") {
            const returnToReport = new URLSearchParams(window.location.search).get("next") === "report";
            if (onAuthenticated) onAuthenticated();
            else router.replace(returnToReport ? "/report/" : "/evaluation/");
          } else {
            onProfile(result);
          }
        } catch (requestError) {
          if (active) setGoogleError(requestError instanceof Error ? requestError.message : "Google sign-in failed.");
        }
      },
    });
    let renderedWidth = 0;
    const renderButton = () => {
      const width = Math.min(button.clientWidth, 400);
      if (width === 0 || width === renderedWidth) return;
      renderedWidth = width;
      button.replaceChildren();
      identity.renderButton(button, { theme: "outline", size: "large", text: "continue_with", locale: "en", width });
    };
    renderButton();
    const observer = new ResizeObserver(renderButton);
    observer.observe(button);
    return () => {
      active = false;
      observer.disconnect();
      button.replaceChildren();
    };
  }, [googleConfig, googleReady, onProfile, onAuthenticated, router]);

  if (!googleConfig && !googleError) return null;

  return (
    <div className="space-y-2">
      {googleConfig && (
        <>
          {!googleReady && <p role="status" className="text-sm text-slate-600">Waiting for Google sign-in to load…</p>}
          <p className="text-sm font-semibold text-slate-900">Use your CAPSU Google account</p>
          <div ref={googleButton} className="w-full" />
        </>
      )}
      {googleError && <p role="alert" className="text-sm text-red-700">{googleError}</p>}
    </div>
  );
}
