"use client";

import { useEffect, useMemo, useRef, useState } from "react";

export type SearchableSelectOption = {
  value: string;
  label: string;
  selectedLabel?: string;
  description?: string;
  searchText?: string;
};

type SearchableSelectProps = {
  id: string;
  label: string;
  value: string;
  options: SearchableSelectOption[];
  onChange: (value: string) => void;
  disabled?: boolean;
  placeholder: string;
  emptyMessage?: string;
};

export default function SearchableSelect({
  id,
  label,
  value,
  options,
  onChange,
  disabled = false,
  placeholder,
  emptyMessage = "No options match your search.",
}: SearchableSelectProps) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const activeOptionRef = useRef<HTMLLIElement>(null);
  const normalizedQuery = query.trim().toLowerCase();
  const filteredOptions = useMemo(
    () => options.filter((option) =>
      [option.label, option.description, option.searchText]
        .filter(Boolean)
        .join(" ")
        .toLowerCase()
        .includes(normalizedQuery),
    ),
    [normalizedQuery, options],
  );
  const selectedOption = options.find((option) => option.value === value);
  const activeOptionId = open && filteredOptions[activeIndex]
    ? `${id}-option-${activeIndex}`
    : undefined;

  useEffect(() => {
    if (open) activeOptionRef.current?.scrollIntoView({ block: "nearest" });
  }, [activeIndex, filteredOptions, open]);

  function chooseOption(option: SearchableSelectOption) {
    onChange(option.value);
    setOpen(false);
    setQuery("");
  }

  return (
    <div className="min-w-0 text-sm font-semibold text-slate-700">
      <label htmlFor={id}>{label}</label>
      <div
        className="relative mt-1.5"
        onBlur={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget as Node | null)) {
            setOpen(false);
            setQuery("");
          }
        }}
      >
        <input
          ref={inputRef}
          id={id}
          type="text"
          role="combobox"
          aria-expanded={open}
          aria-controls={`${id}-listbox`}
          aria-autocomplete="list"
          aria-activedescendant={activeOptionId}
          autoComplete="off"
          value={open ? query : selectedOption?.selectedLabel ?? selectedOption?.label ?? ""}
          onFocus={() => {
            if (!open) {
              setOpen(true);
              setQuery("");
              setActiveIndex(0);
            }
          }}
          onChange={(event) => {
            setQuery(event.target.value);
            setOpen(true);
            setActiveIndex(0);
          }}
          onKeyDown={(event) => {
            if (event.key === "ArrowDown" && filteredOptions.length) {
              event.preventDefault();
              if (!open) {
                setOpen(true);
                setQuery("");
                setActiveIndex(0);
              } else {
                setActiveIndex((index) => (index + 1) % filteredOptions.length);
              }
            } else if (event.key === "ArrowUp" && filteredOptions.length) {
              event.preventDefault();
              setOpen(true);
              setActiveIndex((index) => (index - 1 + filteredOptions.length) % filteredOptions.length);
            } else if (event.key === "Enter" && open && filteredOptions[activeIndex]) {
              event.preventDefault();
              chooseOption(filteredOptions[activeIndex]);
            } else if (event.key === "Escape" && open) {
              event.preventDefault();
              setOpen(false);
              setQuery("");
            }
          }}
          disabled={disabled}
          placeholder={placeholder}
          className="block w-full min-w-0 rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 pr-10 text-sm text-slate-900 outline-none focus:border-teal-600 focus:ring-4 focus:ring-teal-600/10 disabled:bg-slate-100"
        />
        <button
          type="button"
          aria-label={`${open ? "Close" : "Open"} ${label.toLowerCase()} options`}
          aria-expanded={open}
          disabled={disabled}
          onMouseDown={(event) => event.preventDefault()}
          onClick={() => {
            if (open) {
              setOpen(false);
              setQuery("");
            } else {
              setOpen(true);
              setQuery("");
              setActiveIndex(0);
              inputRef.current?.focus();
            }
          }}
          className="absolute inset-y-0 right-0 flex w-10 items-center justify-center text-slate-500 disabled:opacity-50"
        >
          <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-4 w-4">
            <path fillRule="evenodd" d="M5.22 7.22a.75.75 0 0 1 1.06 0L10 10.94l3.72-3.72a.75.75 0 1 1 1.06 1.06l-4.25 4.25a.75.75 0 0 1-1.06 0L5.22 8.28a.75.75 0 0 1 0-1.06Z" clipRule="evenodd" />
          </svg>
        </button>
        {open && (
          <ul
            id={`${id}-listbox`}
            role="listbox"
            aria-label={`${label} options`}
            className="absolute z-20 mt-1 max-h-[min(24rem,50dvh)] w-full space-y-1 overflow-y-auto rounded-xl border border-slate-200 bg-white p-1.5 shadow-lg"
          >
            {filteredOptions.length ? filteredOptions.map((option, index) => {
              const isSelected = option.value === value;
              const isActive = index === activeIndex;
              return (
                <li
                  key={option.value}
                  ref={isActive ? activeOptionRef : null}
                  id={`${id}-option-${index}`}
                  role="option"
                  aria-selected={isSelected}
                  onMouseDown={(event) => event.preventDefault()}
                  onMouseEnter={() => setActiveIndex(index)}
                  onClick={() => chooseOption(option)}
                  className={`cursor-pointer rounded-lg px-3 py-2 text-sm font-medium ${
                    isActive ? "bg-teal-50 text-teal-950" : "text-slate-800 hover:bg-slate-50"
                  }`}
                >
                  <span className="block">{option.label}</span>
                  {option.description && (
                    <span className="mt-0.5 block text-xs font-normal text-slate-600">{option.description}</span>
                  )}
                </li>
              );
            }) : (
              <li role="option" aria-disabled="true" aria-selected="false" className="px-3 py-2 text-sm font-normal text-slate-600">
                {emptyMessage}
              </li>
            )}
          </ul>
        )}
      </div>
    </div>
  );
}
