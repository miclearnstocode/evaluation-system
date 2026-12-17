"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { ApiRequestError, apiFetch, apiUrl, reportGoogleLoadFailure, signInRequest } from "../lib/api";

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
    ux_mode: "popup" | "redirect";
    login_uri?: string;
    callback?: (response: { credential: string }) => void;
  }) => void;
  renderButton: (element: HTMLElement, options: { theme: string; size: string; text: string; locale: string; width: number }) => void;
};
function googleIdentity() {
  return (window as Window & { google?: { accounts?: { id?: GoogleIdentity } } }).google?.accounts?.id;
}

function credentialEmail(credential: string): string | null {
  try {
    const encoded = credential.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    const { email } = JSON.parse(atob(encoded));
    return typeof email === "string" ? email : null;
  } catch {
    return null;
  }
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
  const [retryAttempt, setRetryAttempt] = useState(0);
  const [slowSignIn, setSlowSignIn] = useState(false);
  const [messengerWebView, setMessengerWebView] = useState<boolean | null>(null);

  useEffect(() => {
    const frame = window.requestAnimationFrame(() => {
      const userAgent = navigator.userAgent;
      setMessengerWebView(/FBAN|FBAV|FB_IAB|Messenger/i.test(userAgent));
      if (new URLSearchParams(window.location.search).get("google_error") === "1") {
        setGoogleError("Google sign-in could not be completed. Please try again.");
      }
    });
    return () => window.cancelAnimationFrame(frame);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    const flow = onAuthenticated ? "report" : resumeRegistration ? "register" : "login";
    const params = new URLSearchParams({ flow });
    if (flow === "report" || new URLSearchParams(window.location.search).get("next") === "report") {
      params.set("next", "report");
    }
    if (resumeRegistration) params.set("resume_registration", "1");
    apiFetch<GoogleConfig | { client_id: null } | { profile: GoogleProfile }>(
      `/api/auth/google/config?${params.toString()}`,
      { signal: AbortSignal.any([controller.signal, AbortSignal.timeout(15000)]) },
    )
      .then(config => {
        if (controller.signal.aborted) return;
        if ("profile" in config) onProfile(config.profile);
        else if (config.client_id) setGoogleConfig(config);
        else setGoogleError("Google sign-in is currently unavailable.");
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        if (error instanceof ApiRequestError) {
          setGoogleError(`Google sign-in setup failed (HTTP ${error.status}). Please try again.`);
        } else if (error instanceof Error && error.name === "TimeoutError") {
          setGoogleError("Google sign-in setup timed out. Check your connection and try again.");
        } else {
          setGoogleError("Could not reach the Google sign-in service. Check your connection and try again.");
        }
      });
    return () => controller.abort();
  }, [onAuthenticated, onProfile, resumeRegistration, retryAttempt]);

  useEffect(() => {
    if (!googleConfig) return;
    if (googleIdentity()) {
      const frame = window.requestAnimationFrame(() => setGoogleReady(true));
      return () => window.cancelAnimationFrame(frame);
    }
    const script = document.createElement("script");
    script.src = "https://accounts.google.com/gsi/client?hl=en";
    script.async = true;
    const fail = () => {
      clearTimeout(timeout);
      script.onload = null;
      script.onerror = null;
      script.remove();
      reportGoogleLoadFailure();
      setGoogleError("Google sign-in could not load. Check your connection and try again.");
    };
    const timeout = setTimeout(fail, 15000);
    script.onload = () => {
      clearTimeout(timeout);
      if (googleIdentity()) setGoogleReady(true);
      else fail();
    };
    script.onerror = fail;
    document.head.appendChild(script);
    return () => {
      clearTimeout(timeout);
      script.onload = null;
      script.onerror = null;
      script.remove();
    };
  }, [googleConfig]);

  useEffect(() => {
    const identity = googleIdentity();
    const button = googleButton.current;
    if (!googleReady || !googleConfig || !identity || !button || messengerWebView === null) return;
    let active = true;
    let signingIn = false;
    const handleCredential = async ({ credential }: { credential: string }) => {
      if (!active || signingIn) return;
      signingIn = true;
      setGoogleError("");
      try {
        const result = await signInRequest<GoogleResponse>(
          "/api/auth/google", { credential }, () => { if (active) setSlowSignIn(true); },
          credentialEmail(credential), () => ({ status: "authenticated" }),
        );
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
      } finally {
        signingIn = false;
        if (active) setSlowSignIn(false);
      }
    };

    if (messengerWebView) {
      identity.initialize({
        ...googleConfig,
        ux_mode: "redirect",
        login_uri: new URL(apiUrl("/api/auth/google/redirect"), window.location.origin).toString(),
      });
    } else {
      identity.initialize({
        ...googleConfig,
        ux_mode: "popup",
        callback: handleCredential,
      });
    }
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
  }, [googleConfig, googleReady, messengerWebView, onProfile, onAuthenticated, router]);

  if (!googleConfig && !googleError) return null;

  return (
    <div className="space-y-2">
      {googleConfig && (
        <>
          {!googleReady && !googleError && <p role="status" className="text-sm text-slate-600">Waiting for Google sign-in to load…</p>}
          <p className="text-sm font-semibold text-slate-900">Use your CAPSU Google account</p>
          <div ref={googleButton} className="w-full" />
        </>
      )}
      {slowSignIn && <p role="status" className="text-sm text-slate-600">Still signing in…</p>}
      {googleError && (
        <>
          <p role="alert" className="text-sm text-red-700">{googleError}</p>
          <button type="button" className="text-sm font-semibold text-capsu-blue underline"
            onClick={() => {
              setGoogleError("");
              setGoogleConfig(null);
              setGoogleReady(false);
              setRetryAttempt((attempt) => attempt + 1);
            }}>
            Retry Google sign-in
          </button>
        </>
      )}
    </div>
  );
}
