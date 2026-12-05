import { useCallback, useEffect, useState } from "react";
import {
  CaretLeft,
  CaretRight,
  ClockCounterClockwise,
  MagnifyingGlass,
  X,
} from "@phosphor-icons/react";
import { apiClient } from "../api/client";
import type { WindowsEventItem } from "../types/api";
import { formatUtcToLocal } from "../utils/format";
import { translateEventSummary } from "../utils/plainEnglish";
import { BezelCard } from "../components/ui/BezelCard";
import {
  EmptyState,
  ErrorBanner,
  SkeletonBlock,
  StatusBadge,
} from "../components/ui/StatePrimitives";

export function EventExplorerView() {
  const [drive, setDrive] = useState("");
  const [provider, setProvider] = useState("");
  const [eventId, setEventId] = useState("");
  const [severity, setSeverity] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [search, setSearch] = useState("");
  const [sortBy, setSortBy] = useState("time_created_utc");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");
  const [page, setPage] = useState(1);
  const [events, setEvents] = useState<WindowsEventItem[]>([]);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedEvent, setSelectedEvent] = useState<WindowsEventItem | null>(null);

  const localTz = Intl.DateTimeFormat().resolvedOptions().timeZone || "Local";

  const loadEvents = useCallback(async () => {
    setLoading(true);
    setError(null);
    const cleanedEventId = eventId.trim();
    if (cleanedEventId && !/^\d+$/.test(cleanedEventId)) {
      setLoading(false);
      setError("Event ID must be a numeric identifier (e.g. 129, 51, 153).");
      return;
    }
    if (dateFrom && dateTo && dateFrom > dateTo) {
      setLoading(false);
      setEvents([]);
      setTotal(0);
      setTotalPages(1);
      setError(
        `Invalid date range: "From date (${dateFrom})" cannot be after "To date (${dateTo})".`,
      );
      return;
    }
    try {
      const res = await apiClient.getEvents({
        page,
        page_size: 20,
        drive: drive || undefined,
        provider: provider.trim() || undefined,
        event_id: cleanedEventId || undefined,
        severity: severity || undefined,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        search: search.trim() || undefined,
        sort_by: sortBy,
        sort_dir: sortDir,
      });
      setEvents(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load Windows events.");
    } finally {
      setLoading(false);
    }
  }, [page, drive, provider, eventId, severity, dateFrom, dateTo, search, sortBy, sortDir]);

  const resetFilters = () => {
    setDrive("");
    setProvider("");
    setEventId("");
    setSeverity("");
    setDateFrom("");
    setDateTo("");
    setSearch("");
    setSortBy("time_created_utc");
    setSortDir("desc");
    setPage(1);
  };

  useEffect(() => {
    void loadEvents();
  }, [loadEvents]);

  return (
    <section className="space-y-6 animate-fade-up">
      <div>
        <span className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-3 py-1 text-[10px] font-medium uppercase tracking-[0.2em] text-zinc-400">
          <ClockCounterClockwise size={12} weight="regular" className="text-emerald-400" />
          Activity Log
        </span>
        <h1 className="mt-3 text-3xl font-semibold tracking-tight text-zinc-50">
          Storage activity & events
        </h1>
        <p className="mt-1 text-sm text-zinc-400">
          Plain-English summaries of Windows storage events with expandable technical evidence.
        </p>
      </div>

      {/* Filter Bar */}
      <BezelCard innerClassName="p-4 md:p-5">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <div>
            <label htmlFor="ev-drive" className="mb-1.5 block text-[11px] font-medium text-zinc-400">
              Drive letter
            </label>
            <select
              id="ev-drive"
              value={drive}
              onChange={(e) => {
                setDrive(e.target.value);
                setPage(1);
              }}
              className="w-full rounded-xl border border-white/10 bg-[#050505] px-3 py-2 text-xs text-zinc-100 outline-none focus:border-emerald-500/50"
            >
              <option value="">All drives</option>
              <option value="C">C:</option>
              <option value="E">E:</option>
              <option value="F">F:</option>
              <option value="UNMAPPED">Unmapped</option>
            </select>
          </div>

          <div>
            <label htmlFor="ev-provider" className="mb-1.5 block text-[11px] font-medium text-zinc-400">
              Provider
            </label>
            <input
              id="ev-provider"
              type="text"
              placeholder="e.g. UASPStor, disk, Ntfs"
              value={provider}
              onChange={(e) => {
                setProvider(e.target.value);
                setPage(1);
              }}
              className="w-full rounded-xl border border-white/10 bg-[#050505] px-3 py-2 text-xs text-zinc-100 placeholder:text-zinc-600 outline-none focus:border-emerald-500/50"
            />
          </div>

          <div>
            <label htmlFor="ev-id" className="mb-1.5 block text-[11px] font-medium text-zinc-400">
              Event ID
            </label>
            <input
              id="ev-id"
              type="text"
              placeholder="e.g. 129, 51, 153"
              value={eventId}
              onChange={(e) => {
                setEventId(e.target.value);
                setPage(1);
              }}
              className="w-full rounded-xl border border-white/10 bg-[#050505] px-3 py-2 font-mono text-xs text-zinc-100 placeholder:text-zinc-600 outline-none focus:border-emerald-500/50"
            />
          </div>

          <div>
            <label htmlFor="ev-severity" className="mb-1.5 block text-[11px] font-medium text-zinc-400">
              Severity
            </label>
            <select
              id="ev-severity"
              value={severity}
              onChange={(e) => {
                setSeverity(e.target.value);
                setPage(1);
              }}
              className="w-full rounded-xl border border-white/10 bg-[#050505] px-3 py-2 text-xs text-zinc-100 outline-none focus:border-emerald-500/50"
            >
              <option value="">All severities</option>
              <option value="Critical">Critical</option>
              <option value="Error">Error</option>
              <option value="Warning">Warning</option>
              <option value="Information">Information</option>
            </select>
          </div>

          <div>
            <label htmlFor="ev-date" className="mb-1.5 block text-[11px] font-medium text-zinc-400">
              From date (UTC filter)
            </label>
            <input
              id="ev-date"
              type="date"
              value={dateFrom}
              onChange={(e) => {
                setDateFrom(e.target.value);
                setPage(1);
              }}
              className="w-full rounded-xl border border-white/10 bg-[#050505] px-3 py-2 font-mono text-xs text-zinc-100 outline-none focus:border-emerald-500/50"
            />
          </div>
        </div>

        <div className="mt-3 grid grid-cols-1 gap-3 border-t border-white/[0.06] pt-3 sm:grid-cols-2 lg:grid-cols-5">
          <div className="sm:col-span-2">
            <label htmlFor="ev-search" className="mb-1.5 block text-[11px] font-medium text-zinc-400">
              Message / correlation search
            </label>
            <input
              id="ev-search"
              type="text"
              placeholder="Search message, provider, RaidPort..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              className="w-full rounded-xl border border-white/10 bg-[#050505] px-3 py-2 text-xs text-zinc-100 placeholder:text-zinc-600 outline-none focus:border-emerald-500/50"
            />
          </div>

          <div>
            <label htmlFor="ev-date-to" className="mb-1.5 block text-[11px] font-medium text-zinc-400">
              To date (UTC filter)
            </label>
            <input
              id="ev-date-to"
              type="date"
              value={dateTo}
              onChange={(e) => {
                setDateTo(e.target.value);
                setPage(1);
              }}
              className="w-full rounded-xl border border-white/10 bg-[#050505] px-3 py-2 font-mono text-xs text-zinc-100 outline-none focus:border-emerald-500/50"
            />
          </div>

          <div>
            <label htmlFor="ev-sort-by" className="mb-1.5 block text-[11px] font-medium text-zinc-400">
              Sort by
            </label>
            <div className="flex gap-2">
              <select
                id="ev-sort-by"
                value={sortBy}
                onChange={(e) => {
                  setSortBy(e.target.value);
                  setPage(1);
                }}
                className="w-full rounded-xl border border-white/10 bg-[#050505] px-3 py-2 text-xs text-zinc-100 outline-none focus:border-emerald-500/50"
              >
                <option value="time_created_utc">Timestamp</option>
                <option value="event_id">Event ID</option>
                <option value="provider">Provider</option>
                <option value="level">Severity</option>
                <option value="drive_letter">Drive</option>
                <option value="record_id">Record ID</option>
              </select>
              <button
                type="button"
                onClick={() => {
                  setSortDir((d) => (d === "desc" ? "asc" : "desc"));
                  setPage(1);
                }}
                aria-label="Toggle sort direction"
                className="rounded-xl border border-white/10 bg-[#050505] px-2.5 py-2 font-mono text-[11px] uppercase text-zinc-200 transition hover:bg-white/[0.06]"
              >
                {sortDir}
              </button>
            </div>
          </div>

          <div className="flex items-end">
            <button
              type="button"
              onClick={resetFilters}
              className="w-full rounded-xl border border-white/10 bg-white/[0.04] px-3 py-2 text-xs font-medium text-zinc-200 transition hover:bg-white/[0.08] active:scale-[0.98]"
            >
              Reset filters
            </button>
          </div>
        </div>
      </BezelCard>

      {error ? <ErrorBanner message={error} onRetry={loadEvents} /> : null}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Table */}
        <BezelCard
          className={selectedEvent ? "lg:col-span-8" : "lg:col-span-12"}
          innerClassName="overflow-hidden"
        >
          {loading ? (
            <div className="space-y-3 p-5">
              <SkeletonBlock className="h-10" />
              <SkeletonBlock className="h-10" />
              <SkeletonBlock className="h-10" />
              <SkeletonBlock className="h-10" />
            </div>
          ) : error && events.length === 0 ? (
            <div className="p-6 text-center text-xs text-zinc-400">
              Fix the filter error above to query storage events.
            </div>
          ) : events.length === 0 ? (
            <div className="p-6">
              <EmptyState
                icon={<MagnifyingGlass size={20} weight="light" />}
                title="No matching storage events"
                description="Adjust your drive, provider, event ID, or date filters to inspect historical Windows storage logs."
              />
            </div>
          ) : (
            <>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-white/[0.07] bg-white/[0.02] text-[11px] uppercase tracking-wider text-zinc-400">
                    <tr>
                      <th className="px-4 py-3 font-medium">Time (Local · {localTz})</th>
                      <th className="px-4 py-3 font-medium">Summary</th>
                      <th className="px-4 py-3 font-medium">Provider · ID</th>
                      <th className="px-4 py-3 font-medium">Severity</th>
                      <th className="px-4 py-3 font-medium">Drive</th>
                      <th className="px-4 py-3 font-medium">Correlation</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/[0.05]">
                    {events.map((ev) => {
                      const isSelected = selectedEvent?.id === ev.id;
                      return (
                        <tr
                          key={`${ev.provider}-${ev.record_id}-${ev.id}`}
                          tabIndex={0}
                          aria-selected={isSelected}
                          onClick={() => setSelectedEvent(ev)}
                          onKeyDown={(e) => {
                            if (e.key === "Enter" || e.key === " ") {
                              e.preventDefault();
                              setSelectedEvent(ev);
                            }
                          }}
                          className={`cursor-pointer transition-colors hover:bg-white/[0.04] ${
                            isSelected ? "bg-emerald-500/[0.07]" : ""
                          }`}
                        >
                          <td className="whitespace-nowrap px-4 py-3 font-mono tabular-nums text-zinc-300">
                            {formatUtcToLocal(ev.time_created_utc)}
                          </td>
                          <td className="px-4 py-3 text-zinc-200">
                            {translateEventSummary(ev)}
                          </td>
                          <td className="px-4 py-3 font-mono text-zinc-400">
                            {ev.provider} · {ev.event_id}
                          </td>
                          <td className="px-4 py-3">
                            <StatusBadge status={ev.level || "INFO"} />
                          </td>
                          <td className="px-4 py-3 font-mono text-zinc-200">
                            {ev.drive_letter ? `${ev.drive_letter}:` : "UNMAPPED"}
                          </td>
                          <td className="px-4 py-3">
                            <StatusBadge status={ev.correlation_status || "UNMAPPED"} />
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              {/* Pagination Footer */}
              <div className="flex items-center justify-between border-t border-white/[0.07] px-4 py-3 text-xs text-zinc-400">
                <span className="font-mono tabular-nums">
                  {total} events · Page {page} of {totalPages}
                </span>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={page <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    className="flex h-8 w-8 items-center justify-center rounded-full border border-white/10 bg-white/[0.03] text-zinc-200 transition hover:bg-white/[0.08] disabled:opacity-40"
                    aria-label="Previous page"
                  >
                    <CaretLeft size={14} weight="regular" />
                  </button>
                  <button
                    type="button"
                    disabled={page >= totalPages}
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    className="flex h-8 w-8 items-center justify-center rounded-full border border-white/10 bg-white/[0.03] text-zinc-200 transition hover:bg-white/[0.08] disabled:opacity-40"
                    aria-label="Next page"
                  >
                    <CaretRight size={14} weight="regular" />
                  </button>
                </div>
              </div>
            </>
          )}
        </BezelCard>

        {/* Evidence Drawer */}
        {selectedEvent ? (
          <BezelCard className="lg:col-span-4" innerClassName="p-5">
            <div className="flex items-start justify-between gap-2 border-b border-white/[0.06] pb-3">
              <div>
                <span className="font-mono text-[11px] text-zinc-500">
                  RecordId #{selectedEvent.record_id}
                </span>
                <h2 className="mt-0.5 text-sm font-semibold text-zinc-100">
                  {selectedEvent.provider} · Event {selectedEvent.event_id}
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setSelectedEvent(null)}
                aria-label="Close event inspector"
                className="rounded-full p-1.5 text-zinc-400 hover:bg-white/10 hover:text-zinc-100"
              >
                <X size={15} weight="regular" />
              </button>
            </div>

            <dl className="mt-4 space-y-2.5 text-xs">
              <div className="flex justify-between gap-2">
                <dt className="text-zinc-500">Created ({localTz})</dt>
                <dd className="font-mono tabular-nums text-zinc-200">
                  {formatUtcToLocal(selectedEvent.time_created_utc)}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-zinc-500">Created (UTC)</dt>
                <dd className="font-mono tabular-nums text-zinc-400">
                  {selectedEvent.time_created_utc}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-zinc-500">Hardware UID</dt>
                <dd className="truncate font-mono text-zinc-200">
                  {selectedEvent.hardware_uid || "Unassigned"}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-zinc-500">Correlation</dt>
                <dd className="font-mono text-zinc-200">
                  {selectedEvent.correlation_status || "UNMAPPED"}
                </dd>
              </div>
            </dl>

            {selectedEvent.correlation_reason ? (
              <div className="mt-4 rounded-xl border border-white/[0.06] bg-white/[0.02] p-3">
                <span className="text-[10px] font-medium uppercase tracking-wider text-zinc-500">
                  Correlation evidence
                </span>
                <p className="mt-1 text-xs leading-relaxed text-zinc-300">
                  {selectedEvent.correlation_reason}
                </p>
              </div>
            ) : null}

            <div className="mt-4 rounded-xl border border-white/[0.06] bg-[#050505] p-3">
              <span className="text-[10px] font-medium uppercase tracking-wider text-zinc-500">
                Raw event message
              </span>
              <pre className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap font-mono text-[11px] leading-relaxed text-zinc-300">
                {selectedEvent.message || "No message payload recorded."}
              </pre>
            </div>
          </BezelCard>
        ) : null}
      </div>
    </section>
  );
}
