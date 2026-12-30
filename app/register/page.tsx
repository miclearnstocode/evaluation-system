"use client";

import Link from "next/link";
import Image from "next/image";
import GoogleSignIn, { type GoogleProfile } from "../components/google-sign-in";
import { useRouter } from "next/navigation";
import AuthBuilding from "../components/auth-building";
import LegalModal, { LegalDocument } from "../components/legal-modal";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { apiFetch } from "../lib/api";
import { getTargetLocationLabel, type TargetType } from "../lib/targets";

type SelectOption = { value: string; label: string };
type MembershipOption = {
  id: string;
  name: string;
  unit_code: string;
  target_type: TargetType;
  campus_code: string | null;
  student_leader_available: boolean;
};
type RegistrationOptions = {
  position_roles: SelectOption[];
  locations: { id: number; code: string; name: string; is_central: boolean | number }[];
  service_years: SelectOption[];
  memberships: MembershipOption[];
  office_sections: { target_type: TargetType; label: string; offices: MembershipOption[] }[];
};
type RegistrationCampus = {
  location_code: string | null;
  roster_record_found: boolean;
  position_role: "student_leader" | null;
  allowed_position_roles: string[];
};

const fieldClassName =
  "mt-1.5 w-full rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm text-slate-900 outline-none transition placeholder:text-slate-400 focus:border-teal-600 focus:ring-4 focus:ring-teal-600/10 disabled:bg-slate-100 disabled:text-slate-500";

const labelClassName = "block text-sm font-semibold text-slate-700";

const centralOfficeNames: ReadonlyMap<string, string> = new Map([
  ["MIS", "Management Information System"],
  ["PIO", "Public Information Office"],
  ["HR", "Human Resource"],
]);

const facultyOfficeOrder: Record<TargetType, number> = {
  vice_president: 0,
  campus_administrator: 1,
  satellite_college_director: 2,
  director: 3,
  rde_director: 4,
  rde_center_director: 5,
  office: 6,
};

function usesCentralOffice(role: string) {
  return role === "director" || role === "vice_president" || role === "head_of_office";
}

function officeAvailable(office: MembershipOption, role: string) {
  return role !== "student_leader" || office.student_leader_available;
}

function StepCard({
  step,
  title,
  description,
  children,
}: {
  step: number;
  title: string;
  description: string;
  children: React.ReactNode;
}) {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm transition hover:shadow-md sm:p-7">
      <div className="mb-5 flex items-start gap-3">
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-teal-50 text-sm font-bold text-teal-700 ring-1 ring-teal-600/20">
          {step}
        </span>
        <div>
          <h2 className="text-base font-semibold text-slate-900">{title}</h2>
          <p className="mt-0.5 text-sm text-slate-500">{description}</p>
        </div>
      </div>
      {children}
    </section>
  );
}

function RegistrationSkeleton() {
  const fieldPlaceholder = (
    <div className="space-y-2">
      <div className="h-3 w-24 rounded bg-slate-200" />
      <div className="h-11 rounded-xl bg-slate-100" />
    </div>
  );

  return (
    <div role="status" className="space-y-5">
      <span className="sr-only">Loading registration form…</span>
      <div aria-hidden="true" className="space-y-5 motion-safe:animate-pulse">
        <section className="space-y-5 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-7">
          <div className="flex items-center gap-3">
            <div className="size-9 rounded-full bg-teal-100" />
            <div className="space-y-2">
              <div className="h-4 w-36 rounded bg-slate-200" />
              <div className="h-3 w-24 rounded bg-slate-100" />
            </div>
          </div>
          <div className="grid gap-5 sm:grid-cols-2">{fieldPlaceholder}{fieldPlaceholder}</div>
        </section>
        <section className="space-y-5 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-7">
          <div className="flex items-center gap-3">
            <div className="size-9 rounded-full bg-teal-100" />
            <div className="space-y-2">
              <div className="h-4 w-32 rounded bg-slate-200" />
              <div className="h-3 w-40 rounded bg-slate-100" />
            </div>
          </div>
          {fieldPlaceholder}
          {fieldPlaceholder}
        </section>
      </div>
    </div>
  );
}

export default function RegisterPage() {
  const router = useRouter();
  const [googleEmail, setGoogleEmail] = useState("");
  const [options, setOptions] = useState<RegistrationOptions | null>(null);
  const [optionsError, setOptionsError] = useState("");
  const [loadingOptions, setLoadingOptions] = useState(true);
  const [optionsAttempt, setOptionsAttempt] = useState(0);
  const [selectedPositionRole, setPositionRole] = useState("");
  const [selectedOfficeCodes, setSelectedOfficeCodes] = useState<string[]>([]);
  const [selectedLocationCode, setLocationCode] = useState("");
  const [rosterCampus, setRosterCampus] = useState<(RegistrationCampus & { email: string }) | null>(null);
  const [rosterAttempt, setRosterAttempt] = useState(0);
  const [rosterError, setRosterError] = useState("");
  const rosterLocation = rosterCampus?.email === googleEmail ? rosterCampus : null;
  const allowedPositionRoles = rosterLocation?.allowed_position_roles;
  const positionRole = rosterLocation?.position_role ??
    (allowedPositionRoles?.includes(selectedPositionRole) ? selectedPositionRole : "");
  const roleLocked = Boolean(rosterLocation?.position_role);
  const checkingRoster = !rosterLocation && !rosterError;
  const centralOfficeLocation = options?.locations.find(location => Boolean(location.is_central));
  const centralOfficeCode = centralOfficeLocation?.code ?? "";
  const rosterCampusOption = options?.locations.find(
    location => location.code === rosterLocation?.location_code,
  );
  const rosterCampusLabel = rosterCampusOption
    ? getTargetLocationLabel(rosterCampusOption.name, Boolean(rosterCampusOption.is_central))
    : rosterLocation?.location_code;
  const showRosterCampus = !positionRole || !usesCentralOffice(positionRole);
  const rosterCampusLocked = showRosterCampus && Boolean(rosterLocation?.location_code);
  const waitingForRoster = showRosterCampus && !rosterLocation;
  const rosterCampusUnavailable = showRosterCampus &&
    Boolean(rosterLocation?.roster_record_found && !rosterLocation.location_code);
  const locationCode = rosterCampusLocked ? rosterLocation?.location_code ?? ""
    : !positionRole || waitingForRoster || rosterCampusUnavailable ? ""
    : usesCentralOffice(positionRole) ? centralOfficeCode
      : (positionRole === "teaching_faculty" || positionRole === "student_leader" ||
        rosterLocation?.roster_record_found) && selectedLocationCode === centralOfficeCode
        ? "" : selectedLocationCode;
  const [yearsOfService, setYearsOfService] = useState("");
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [acceptedTerms, setAcceptedTerms] = useState(false);
  const [legalDocument, setLegalDocument] = useState<LegalDocument | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const completeGoogleProfile = useCallback((profile: GoogleProfile) => {
    setRosterError("");
    setGoogleEmail(profile.email);
    setFirstName(profile.first_name);
    setLastName(profile.last_name);
    setError("");
  }, []);

  useEffect(() => {
    if (!googleEmail) return;
    const controller = new AbortController();
    apiFetch<RegistrationCampus>("/api/auth/registration-campus", { signal: controller.signal })
      .then((data) => {
        if (!controller.signal.aborted) {
          setRosterError("");
          setRosterCampus({ ...data, email: googleEmail });
        }
      })
      .catch((problem: unknown) => {
        if (!controller.signal.aborted) {
          setRosterCampus(null);
          setRosterError(problem instanceof Error ? problem.message : "Your roster campus could not be loaded.");
        }
      });
    return () => controller.abort();
  }, [googleEmail, rosterAttempt]);

  useEffect(() => {
    const controller = new AbortController();
    apiFetch<RegistrationOptions>("/api/auth/registration-options", { signal: controller.signal })
      .then((data) => {
        if (!controller.signal.aborted) setOptions(data);
      })
      .catch((requestError: Error) => {
        if (!controller.signal.aborted) setOptionsError(requestError.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoadingOptions(false);
      });
    return () => controller.abort();
  }, [optionsAttempt]);

  const sectionsByType = new Map<TargetType, RegistrationOptions["office_sections"][number]>();
  for (const section of options?.office_sections ?? []) {
    const offices = section.offices.filter((office) => officeAvailable(office, positionRole));
    if (offices.length === 0) continue;

    const sectionType = section.target_type === "office" ? "director" : section.target_type;
    const existing = sectionsByType.get(sectionType);
    if (existing) {
      existing.offices.push(...offices);
    } else {
      sectionsByType.set(sectionType, {
        target_type: sectionType,
        label: sectionType === "director" ? "Central Admin Offices" : section.label,
        offices,
      });
    }
  }
  const officeSections = [...sectionsByType.values()];
  if (positionRole === "teaching_faculty") {
    officeSections.sort((first, second) =>
      facultyOfficeOrder[first.target_type] - facultyOfficeOrder[second.target_type],
    );
  }
  const officeChoices = officeSections.flatMap((section) => section.offices);
  const isStudentLeader = positionRole === "student_leader";
  const showOfficeMembership = positionRole !== "" && !isStudentLeader;

  function retainAvailableOffices(role: string) {
    if (!role || role === "student_leader") {
      setSelectedOfficeCodes([]);
      return;
    }
    setSelectedOfficeCodes((current) => current.filter((code) =>
      options?.memberships.some((office) =>
        office.unit_code === code && officeAvailable(office, role),
      ),
    ));
  }

  async function handleRegister(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!googleEmail || !positionRole) return;
    setError("");
    if (
      selectedOfficeCodes.some(
        (officeCode) => !officeChoices.some((office) => office.unit_code === officeCode),
      )
    ) {
      setError(
        "One of the selected offices/units is no longer available. Reload the page and try again.",
      );
      return;
    }

    setLoading(true);
    try {
      const result = await apiFetch<{ status?: string; authenticated?: boolean }>("/api/auth/register", {
        method: "POST",
        body: JSON.stringify({
          use_google: true,
          first_name: firstName.trim(),
          last_name: lastName.trim(),
          position_role: positionRole,
          office_unit_codes: isStudentLeader ? [] : selectedOfficeCodes,
          location_code: locationCode,
          years_of_service: isStudentLeader ? null : yearsOfService,
        }),
      });
      if (result.authenticated) {
        const returnToReport = new URLSearchParams(window.location.search).get("next") === "report";
        router.replace(returnToReport ? "/report/" : "/evaluation/");
      }
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Registration could not be completed.",
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="relative isolate flex h-dvh flex-col overflow-hidden bg-linear-to-br from-slate-50 via-white to-teal-50/40 text-slate-900">
      <AuthBuilding />
      {/* Header */}
      <header className="z-20 shrink-0 border-b border-slate-200/70 bg-white/80 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-5 py-4">
          <Link href="/" className="flex items-center gap-3">
            <Image
              src="/capsu-logo.webp"
              alt="Capiz State University"
              width={44}
              height={44}
              className="h-11 w-11 rounded-lg object-contain"
            />
            <span className="hidden font-semibold tracking-tight text-[#0C356A] sm:block">
              CAPSU Evaluation System
            </span>
          </Link>
          <Link
            href="/"
            className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-600 transition hover:border-slate-300 hover:text-[#0C356A]"
          >
            <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="h-4 w-4" aria-hidden="true">
              <line x1="19" y1="12" x2="5" y2="12" />
              <polyline points="12 19 5 12 12 5" />
            </svg>
            Sign in
          </Link>
        </div>
      </header>

      <div className="mx-auto min-h-0 w-full max-w-6xl flex-1 overflow-y-auto overscroll-contain px-4 py-5 sm:px-6 lg:overflow-hidden lg:px-8">
        <div className="grid gap-4 lg:h-full lg:grid-cols-[minmax(0,1fr)_minmax(0,1.6fr)] lg:grid-rows-[minmax(0,1fr)] lg:gap-5 xl:gap-7">
          <aside className="min-w-0 lg:max-h-full lg:self-start lg:overflow-y-auto lg:overscroll-contain">
            <div className="overflow-hidden rounded-3xl bg-linear-to-br from-capsu-banner-start via-capsu-banner-middle to-capsu-banner-end p-5 text-white shadow-xl shadow-teal-900/20 xl:p-7">
              <p className="text-xs font-semibold uppercase tracking-[0.18em] text-teal-200">
                Evaluator registration
              </p>
              <h1 className="mt-3 text-2xl font-bold tracking-tight xl:text-3xl">
                Join the evaluation system
              </h1>
              <p className="mt-3 text-sm leading-6 text-teal-50/90">
                Your role, target assignments, and campus determine which evaluations are available
                to you. Create an account and start evaluating right away.
              </p>

              <div className="mt-6 hidden space-y-4 lg:block">
                {[
                  {
                    icon: (
                      <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="h-5 w-5" aria-hidden="true">
                        <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
                      </svg>
                    ),
                    title: "Anonymous by design",
                    text: "Your identity stays private on every evaluation you submit.",
                  },
                  {
                    icon: (
                      <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="h-5 w-5" aria-hidden="true">
                        <polyline points="20 6 9 17 4 12" />
                      </svg>
                    ),
                    title: "Instant activation",
                    text: "Verify your identity using your CAPSU Google account.",
                  },
                  {
                    icon: (
                      <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="h-5 w-5" aria-hidden="true">
                        <circle cx="12" cy="12" r="10" />
                        <polyline points="12 6 12 12 16 14" />
                      </svg>
                    ),
                    title: "Quick setup",
                    text: "Takes only a couple of minutes to complete.",
                  },
                ].map((item) => (
                  <div key={item.title} className="flex items-start gap-3">
                    <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-white/10 text-teal-100 ring-1 ring-white/20">
                      {item.icon}
                    </span>
                    <div>
                      <p className="text-sm font-semibold text-white">{item.title}</p>
                      <p className="mt-0.5 text-xs leading-5 text-teal-100/80">{item.text}</p>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </aside>


          <div
            role="region"
            aria-label="Evaluator registration form"
            tabIndex={0}
            className="min-w-0 rounded-2xl focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 lg:min-h-0 lg:overflow-y-auto lg:overscroll-contain lg:px-2 lg:pb-2 lg:scrollbar-gutter-stable"
          >
            <form onSubmit={handleRegister} className="space-y-5">
              <section className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                {googleEmail ? (
                  <div role="status">
                    <p className="font-semibold text-slate-900">Google account verified</p>
                    <p className="break-all text-sm text-slate-600">{googleEmail}</p>
                    <p className="mt-1 text-sm text-slate-600">Complete your evaluator profile below.</p>
                  </div>
                ) : <GoogleSignIn onProfile={completeGoogleProfile} resumeRegistration />}
              </section>
              {/* Status / errors */}
              {optionsError && (
                <div role="alert" className="flex items-start gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
                  <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true">
                    <circle cx="12" cy="12" r="10" />
                    <line x1="12" y1="8" x2="12" y2="12" />
                    <line x1="12" y1="16" x2="12.01" y2="16" />
                  </svg>
                  <div>
                    <p>{optionsError}</p>
                    <button type="button" onClick={() => { setOptionsError(""); setLoadingOptions(true); setOptionsAttempt((attempt) => attempt + 1); }} className="mt-1 font-semibold underline">
                      Try again
                    </button>
                  </div>
                </div>
              )}

              {(loadingOptions || (Boolean(googleEmail) && checkingRoster)) && <RegistrationSkeleton />}

              {googleEmail && options && !loadingOptions && !checkingRoster && (
                <>
                  {/* Step 1: Personal info */}
                  <StepCard step={1} title="Personal information" description="Tell us who you are.">
                    <div className="grid gap-5 sm:grid-cols-2">
                      <div>
                        <label htmlFor="first-name" className={labelClassName}>
                          First name <span className="text-red-500">*</span>
                        </label>
                        <input
                          id="first-name"
                          type="text"
                          autoComplete="given-name"
                          maxLength={100}
                          value={firstName}
                          onChange={(event) => setFirstName(event.target.value)}
                          required
                          placeholder="Juan"
                          className={fieldClassName}
                        />
                      </div>
                      <div>
                        <label htmlFor="last-name" className={labelClassName}>
                          Last name <span className="text-red-500">*</span>
                        </label>
                        <input
                          id="last-name"
                          type="text"
                          autoComplete="family-name"
                          maxLength={100}
                          value={lastName}
                          onChange={(event) => setLastName(event.target.value)}
                          required
                          placeholder="Dela Cruz"
                          className={fieldClassName}
                        />
                      </div>
                    </div>
                  </StepCard>

                  {/* Step 2: Role & assignment */}
                  <StepCard step={2} title="Role & assignment" description="This helps us match you with the right evaluations.">
                    <div className="space-y-5">
                      <div>
                        <label htmlFor="position-role" className={labelClassName}>
                          Your Position/Role <span className="text-red-500">*</span>
                        </label>
                        <select
                          id="position-role"
                          value={positionRole}
                          disabled={roleLocked || !rosterLocation}
                          onChange={(event) => {
                            setPositionRole(event.target.value);
                            retainAvailableOffices(event.target.value);
                            if (event.target.value === "student_leader") {
                              setYearsOfService("");
                            }
                          }}
                          required
                          className={fieldClassName}
                        >
                          <option value="">{checkingRoster ? "Checking official roster…" : "Choose your role"}</option>
                          {options.position_roles.filter(option =>
                            allowedPositionRoles?.includes(option.value) &&
                            (!centralOfficeCode || locationCode !== centralOfficeCode || !["teaching_faculty", "student_leader"].includes(option.value)),
                          ).map((option) => (
                            <option key={option.value} value={option.value}>{option.label}</option>
                          ))}
                        </select>
                        {roleLocked && <p className="mt-2 text-sm font-semibold text-teal-800">Your student email locks your position to Student Leader.</p>}
                      </div>

                      <div>
                        <label htmlFor="campus-location" className={labelClassName}>
                          Your campus or office location <span className="text-red-500">*</span>
                        </label>
                        <select
                          id="campus-location"
                          disabled={!positionRole || usesCentralOffice(positionRole) || rosterCampusLocked || waitingForRoster || rosterCampusUnavailable}
                          value={locationCode}
                          onChange={(event) => {
                            setLocationCode(event.target.value);
                          }}
                          required
                          className={fieldClassName}
                        >
                          <option value="">{!positionRole ? "Choose your role first" : waitingForRoster ? "Waiting for roster campus" : "Choose your campus/location"}</option>
                          {options.locations.filter(location =>
                            (!usesCentralOffice(positionRole) || Boolean(location.is_central)) &&
                            (!positionRole || !["teaching_faculty", "student_leader"].includes(positionRole) || !location.is_central) &&
                            (!rosterLocation?.roster_record_found || !location.is_central ||
                              location.code === rosterLocation.location_code) &&
                            (!rosterCampusLocked || location.code === rosterLocation?.location_code),
                          ).map((location) => (
                            <option key={location.code} value={location.code}>{getTargetLocationLabel(location.name, Boolean(location.is_central))}</option>
                          ))}
                        </select>
                        {showRosterCampus && rosterError && (
                          <p className="mt-2 text-sm text-red-700" role="alert">
                            {rosterError}{" "}
                            <button type="button" className="font-semibold underline"
                              onClick={() => { setRosterError(""); setRosterAttempt((attempt) => attempt + 1); }}>Try again</button>
                          </p>
                        )}
                        {rosterCampusLocked && (
                          <p className="mt-2 text-sm font-semibold text-teal-800">
                            {rosterCampusLabel}
                          </p>
                        )}
                        {showRosterCampus && !rosterError && !rosterLocation && <p className="mt-2 text-sm text-slate-600" role="status">Checking your roster campus…</p>}
                        {showRosterCampus && rosterLocation && !rosterLocation.roster_record_found && (
                          <p className="mt-2 text-sm text-slate-600">
                            Your email is not in the official roster yet. Choose your campus or office location manually.
                          </p>
                        )}
                        {rosterCampusUnavailable && (
                          <p className="mt-2 text-sm text-red-700" role="alert">
                            Your official roster does not map to an active campus. Contact your administrator.
                          </p>
                        )}
                      </div>

                      {!isStudentLeader && (
                        <div className="animate-in fade-in slide-in-from-top-1 duration-200">
                          <label htmlFor="years-of-service" className={labelClassName}>
                            Years of Service / Stay in CAPSU <span className="text-red-500">*</span>
                          </label>
                          <select
                            id="years-of-service"
                            value={yearsOfService}
                            onChange={(event) => setYearsOfService(event.target.value)}
                            required
                            className={fieldClassName}
                          >
                            <option value="">Choose a range</option>
                            {options.service_years.map((option) => (
                              <option key={option.value} value={option.value}>{option.label}</option>
                            ))}
                          </select>
                        </div>
                      )}
                    </div>
                  </StepCard>

                  {/* Step 3: Office membership */}
                  {showOfficeMembership && (
                    <StepCard step={3} title="Office/Unit membership" description="Optional: select the offices/units you belong to.">
                      <fieldset>
                        <div className="mb-3 flex justify-end">
                          <span className="rounded-full bg-teal-50 px-2.5 py-0.5 text-xs font-semibold text-teal-700 ring-1 ring-teal-600/20">
                            {selectedOfficeCodes.length} selected
                          </span>
                        </div>
                        {officeChoices.length === 0 ? (
                          <p className="rounded-lg border border-dashed border-slate-300 bg-slate-50 px-4 py-6 text-center text-sm text-slate-500">
                            No offices/units are available right now.
                          </p>
                        ) : (
                          <div className="max-h-72 space-y-4 overflow-y-auto pr-1">
                            {officeSections.map(({ target_type, label, offices }) => (
                              <fieldset key={target_type}>
                                <legend className="mb-2 text-sm font-semibold text-slate-700">
                                  {label}
                                </legend>
                                <div className="grid gap-2 sm:grid-cols-2">
                                  {offices.map((office) => {
                                    const checked = selectedOfficeCodes.includes(office.unit_code);
                                    return (
                                      <label
                                        key={office.id}
                                        className={`flex cursor-pointer items-start gap-3 rounded-xl border px-3.5 py-3 text-sm transition ${
                                          checked
                                            ? "border-teal-500 bg-teal-50/70 ring-1 ring-teal-500/20"
                                            : "border-slate-200 bg-white hover:border-slate-300 hover:bg-slate-50"
                                        }`}
                                      >
                                        <input
                                          type="checkbox"
                                          checked={checked}
                                          onChange={(event) => {
                                            setSelectedOfficeCodes((current) =>
                                              event.target.checked
                                                ? [...current, office.unit_code]
                                                : current.filter((code) => code !== office.unit_code),
                                            );
                                          }}
                                          className="mt-0.5 h-4 w-4 shrink-0 rounded accent-[#0047AB]"
                                        />
                                        <span className="flex-1">
                                          <span className="block font-medium text-slate-800">
                                            {office.target_type === "office"
                                              ? (centralOfficeNames.get(office.name) ?? office.name)
                                              : office.name}
                                          </span>
                                        </span>
                                      </label>
                                    );
                                  })}
                                </div>
                              </fieldset>
                            ))}
                          </div>
                        )}
                      </fieldset>
                    </StepCard>
                  )}

                  {/* Feedback */}
                  {error && (
                    <div role="alert" className="flex items-start gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
                      <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true">
                        <circle cx="12" cy="12" r="10" />
                        <line x1="12" y1="8" x2="12" y2="12" />
                        <line x1="12" y1="16" x2="12.01" y2="16" />
                      </svg>
                      <p>{error}</p>
                    </div>
                  )}
                  {/* Submit */}
                  <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
                    <label className="mb-4 flex items-start gap-3 text-xs leading-5 text-slate-600">
                      <input
                        type="checkbox"
                        checked={acceptedTerms}
                        onChange={(event) => setAcceptedTerms(event.target.checked)}
                        required
                        className="mt-0.5 size-4 shrink-0 rounded border-slate-300 accent-teal-700"
                      />
                      <span>
                        I have read and agree to the{" "}
                        <button
                          type="button"
                          onClick={() => setLegalDocument("terms")}
                          className="font-semibold text-teal-800 hover:underline"
                        >
                          Terms of Use
                        </button>{" "}
                        and{" "}
                        <button
                          type="button"
                          onClick={() => setLegalDocument("privacy")}
                          className="font-semibold text-teal-800 hover:underline"
                        >
                          Privacy Policy
                        </button>
                        .
                      </span>
                    </label>
                    <button
                      type="submit"
                      disabled={loading || loadingOptions || !positionRole || !locationCode || !acceptedTerms}
                      className="group flex w-full items-center justify-center gap-2 rounded-xl bg-linear-to-r from-[#0047AB] to-capsu-banner-end px-5 py-3.5 text-sm font-semibold text-white shadow-lg shadow-teal-600/20 transition hover:shadow-teal-600/30 disabled:cursor-not-allowed disabled:opacity-60"
                    >
                      {loading ? (
                        <>
                          <svg className="h-4 w-4 animate-spin" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                            <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                            <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                          </svg>
                          Creating account…
                        </>
                      ) : (
                        <>
                          Create evaluator account
                          <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="h-4 w-4 transition group-hover:translate-x-0.5" aria-hidden="true">
                            <line x1="5" y1="12" x2="19" y2="12" />
                            <polyline points="12 5 19 12 12 19" />
                          </svg>
                        </>
                      )}
                    </button>
                    <p className="mt-3 text-center text-xs leading-5 text-slate-500">
                      By creating an account, you agree to keep evaluations anonymous and confidential.
                    </p>
                  </div>
                </>
              )}
            </form>
          </div>
        </div>
      </div>
      <LegalModal document={legalDocument} onClose={() => setLegalDocument(null)} />
    </main>
  );
}
