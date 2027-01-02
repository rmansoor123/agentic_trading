import { useAsync } from './useAsync'

export type Hist = 'descriptive' | 'untested' | 'researched' | 'promising' | 'inconclusive' | 'rejected'
export interface Stamp { history: Hist; words: string; means: string; context: string | null; differs: string[] }
export interface Borrow { status: string; basis: string; why_not: string[]; squeeze: string[]; short_interest: number | null; days_to_cover: number | null; gap_up: number | null; worst_5: number | null; fee_year: number | null; no_limit: string; recall: string }
export interface Slim {
  id: string; ticker: string; name: string; side: 'buy' | 'short'; module: string; strategy: string; strategy_name: string; h: number | string; state: string; history: Hist; forward: string
  entry: number | null; trigger: number | null; stop: number | null; target: number | null; why_not: string[]; ask: boolean; borrow: Borrow | null; setup: string; dollars: number | null
  value: { net: number | null; ahead: [number | null, number | null] | null; costs: number | null; cases: number | null; limits: string; what: string } | null
}
export interface Trader {
  key: string; name: string; span: string; needs: string[]; missing: string[]; benchmark: string; rule: string; able: boolean; found: number; abstains: boolean; abstains_why: string | null
  sides: Record<'buy' | 'short' | 'ask', { count: number; ids: string[] }>; left_out: { why: string; count: number }[]
}
export interface Register {
  available: boolean; as_of: string; for: string; recorded: boolean; recorded_at: string | null; evenings: number; missed: string[]; faults: string[]; order: string; qualities: Record<string, string>
  modules: Record<string, { leads: number; problem: string | null }>; summary: Record<string, number>; traders: Trader[]; rows: Slim[] | Record<string, Slim>; states: Record<string, number>
  shorts: Record<'identified' | 'probably_easy' | 'unknown' | 'hard' | 'confirmed' | 'feasible' | 'modeled_fills' | 'paper_positions' | 'real_positions', number> & { no_limit: string; basis: string }
  waves: { forecasts: { key: string; name: string; state: string; words: string }[]; definitions: { key: string; name: string; where: string; what: string; spans: string }[]; nested: string }
}
export interface StockRow {
  ticker: string; name: string; industry: string; sector: string; kind: string; words: string; sides: string[]; modules: string[]; plans_differ: boolean; strategies: number; borrow: Borrow | null
  says: { family: string; for: boolean | null; kind: string; says: string }[]; elsewhere: Record<string, string>; passed_count: number; passed_over: { module: string; side: string; source: string; why: string }[]
  views: { id: string; module: string; name: string; side: string; h: number | string; state: string; history: Hist; entry: number | null; trigger: number | null; stop: number | null; target: number | null; exit: string }[]
}
export interface StrategyEvidence {
  key: string; name: string; module: string; side: string; horizon: number | string; version: string; history: Hist; history_words: string; hypothesis: string; limits: string[]
  plan: Record<string, string>; tests: Test[]; context: Test[]; forward: { class: string | null; words: string | null; since: string | null; genuine_evenings: number | null }
}
export interface Test { what: string; verdict: string; source: string; periods: string; n?: number | null; net?: number | null; ahead?: number | null; gross?: number | null; a_year?: number | null; worst?: number | null; worst_case?: string | null; worst_fall?: number | null; limits?: string[]; differs?: string[] }
export interface EvidenceResponse { available: boolean; strategies: StrategyEvidence[]; history: Record<string, number>; forward: Record<string, number>; validated: number; words: Record<string, { name: string; means: string }> }
export interface ReviewResponse {
  available: boolean; since: string; evenings: number; note: string; why: Record<string, number>; table: { module: string; side: string; leads: number; evenings: number; over: number; won: number; ret: number; ahead: number | null; worst: number; best: number; why: Record<string, number> }[]
  best: { ticker: string; side: string; as_of: string; ret: number; modules: string[] }[]; lost: { ticker: string; side: string; module: string; as_of: string; ret: number; cause: string }[]
  missed: { ticker: string; name: string; side: string; h: number; since: string; move: number; where: string; why: string }[]; missed_counts: { h: number; side: string; where: string; count: number }[]; big: Record<string, { least: number; swings: number }>
}
export interface FreshSource { key: string; name: string; state: string; usable: boolean; words: string; need: string; data: string }
export interface Fresh { words: string; sources: FreshSource[]; compatible: boolean; note: string }
export interface PageFresh { closed: boolean; words: string; warn: { name: string; state: string; words: string }[] }
type Four = [number, number, number, number] | { mean: number; low: number; high: number; p: number } | null
export interface StudiesResponse { available: boolean; made: string; words: string[]; hypotheses: { n: number; what: string; early: Four; late: Four; chance: number; holds: boolean }[]; sides: Record<string, SideStudy>; lists: Record<string, Record<'early' | 'late', Record<string, number>>>; later: string }
export interface SideStudy { eligible: Record<'early' | 'late', number>; random: Record<'early' | 'late', number[]>; picked: Record<string, Record<'early' | 'late', number>>; fifths: ({ fifth: number } & Record<'early' | 'late', { n: number; won: number; gains: number; losses: number; costs: number; net: number; ahead: number; range: number[] }>)[] }
export interface ContributionResponse {
  available: boolean; as_of: string; from: string; note: string; words: string[]; top_share: number; top_share_then: number
  rows: { ticker: string; name: string; weight: number; ret: number; contribution: number; fair: number; beyond: number; months: number[]; kind: string }[]
}

async function get<T>(path: string): Promise<T> {
  const r = await fetch(`/api${path}`)
  if (!r.ok) throw new Error(`${r.status} ${r.statusText}`)
  return r.json()
}
export const register = {
  page: () => get<Register>('/registry'), evidence: () => get<EvidenceResponse>('/registry/evidence'), review: () => get<ReviewResponse>('/registry/review'), fresh: () => get<Fresh>('/freshness'),
  stocks: (kind: string, q: string) => get<{ available: boolean; count: number; rows: StockRow[]; summary: Record<string, number> }>(`/registry/stocks?top=60&kind=${kind}&q=${encodeURIComponent(q)}`),
  pageFresh: (p: string) => get<PageFresh>(`/freshness?page=${p}`), contribution: () => get<ContributionResponse>('/registry/contribution'), studies: () => get<StudiesResponse>('/registry/studies'),
}
let stamps: Promise<Record<string, Stamp>> | null = null
const load = (): Promise<Record<string, Stamp>> => (stamps ??= get<Record<string, Stamp>>('/registry/stamps').catch(() => { stamps = null; return {} }))
const NONE: Record<string, Stamp> = {}
export const useStamps = (): Record<string, Stamp> => useAsync(load, []).data ?? NONE
