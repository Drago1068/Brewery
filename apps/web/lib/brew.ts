export type Measurement = {
  id: string;
  type: string;
  value: string;
  unit: string;
  measured_at: string;
  note?: string;
  instrument?: string;
  provenance: string;
  process_point?: string;
  method?: string;
  correction_of_id?: string;
  deviation?: { variance: string; tolerance: string; status: string };
};

export type BrewDetails = {
  id: string;
  status: string;
  started_at: string;
  completed_at?: string;
  revision?: number;
  plan_kind?: string | null;
  logical_plan_hash?: string | null;
  planned: {
    mash_temperature: string;
    temperature_unit: string;
    mash_ph: string;
    mash_ph_tolerance: string;
    mash_gravity: string;
    mash_gravity_tolerance: string;
    mash_duration_minutes: number;
  };
  mash: null | {
    id: string;
    status: string;
    timer: null | {
      id: string;
      status: string;
      started_at: string;
      planned_duration_seconds: number;
      elapsed_seconds: number;
      completed_at?: string;
    };
    measurements: Measurement[];
    notifications: Array<{
      id: string;
      type: string;
      message: string;
      status: string;
      due_at: string;
    }>;
  };
  current_stage?: {
    id: string;
    name: string;
    status: string;
    canonical_stage_type?: string;
  };
  stages?: Array<{
    id: string;
    name: string;
    status: string;
    occurrence_number: number;
    required: boolean;
    canonical_stage_type?: string;
  }>;
  timers?: Array<{
    id: string;
    name: string;
    status: string;
    planned_duration_seconds: number;
    elapsed_seconds: number;
    deadline_at?: string;
    timer_type?: string;
    brew_stage_id?: string;
  }>;
  due_reminders?: Array<{
    id: string;
    message: string;
    status: string;
    type: string;
  }>;
  requirements?: Array<{
    id: string;
    class: string;
    status: string;
    required: boolean;
    waivable?: boolean;
    stage_instance_id?: string;
    definition_key?: string;
    planned_amount?: string;
    planned_unit?: string;
  }>;
  additions?: Array<{
    id: string;
    status: string;
    actual_quantity?: string;
    actual_unit?: string;
    planned_amount?: string;
    planned_unit?: string;
    requirement_id?: string;
  }>;
  waivers?: Array<{ id: string; status: string; reason: string; requirement_id: string }>;
  attachments?: Array<{ id: string; status: string; content_type: string; caption?: string }>;
  notes?: Array<{ id: string; body: string; created_at: string }>;
  next_required_action?: string | null;
  journal: Array<{
    id: string;
    event_type: string;
    message: string;
    created_at: string;
  }>;
};

export function formatDuration(totalSeconds: number): string {
  const safe = Math.max(0, Math.floor(totalSeconds));
  const hours = Math.floor(safe / 3600);
  const minutes = Math.floor((safe % 3600) / 60);
  const seconds = safe % 60;
  return [hours, minutes, seconds].map((value) => String(value).padStart(2, "0")).join(":");
}

export function latestMeasurement(
  measurements: Measurement[],
  type: Measurement["type"],
): Measurement | undefined {
  return measurements.filter((item) => item.type === type).at(-1);
}

export function variance(actual: string | undefined, target: string): string | undefined {
  if (actual === undefined) return undefined;
  const value = Number(actual) - Number(target);
  const precision = target.includes(".") ? target.split(".")[1].length : 0;
  return `${value >= 0 ? "+" : ""}${value.toFixed(precision)}`;
}

/** Idempotency keys must work on non-secure HTTP origins (Docker e2e uses http://web:3000). */
export function newOperationId(): string {
  const c = typeof globalThis !== "undefined" ? globalThis.crypto : undefined;
  if (c && typeof c.randomUUID === "function") return c.randomUUID();
  if (c && typeof c.getRandomValues === "function") {
    const bytes = new Uint8Array(16);
    c.getRandomValues(bytes);
    bytes[6] = (bytes[6] & 0x0f) | 0x40;
    bytes[8] = (bytes[8] & 0x3f) | 0x80;
    const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
    return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
  }
  return `op-${Date.now().toString(16)}-${Math.random().toString(16).slice(2, 10)}`;
}

export type MeasurementContext = {
  unit: string;
  method: string;
  methods: string[];
  vessel?: string;
  needsSampleTemperature: boolean;
  needsCompensated: boolean;
  needsVessel: boolean;
};

export const MEASUREMENT_CONTEXT: Record<string, MeasurementContext> = {
  MASH_PH: {
    unit: "pH",
    method: "METER",
    methods: ["METER", "STRIP", "OTHER"],
    needsSampleTemperature: true,
    needsCompensated: true,
    needsVessel: false,
  },
  MASH_GRAVITY: {
    unit: "SG",
    method: "HYDROMETER",
    methods: ["HYDROMETER", "REFRACTOMETER", "OTHER"],
    needsSampleTemperature: true,
    needsCompensated: false,
    needsVessel: false,
  },
  POST_MASH_GRAVITY: {
    unit: "SG",
    method: "HYDROMETER",
    methods: ["HYDROMETER", "REFRACTOMETER", "OTHER"],
    needsSampleTemperature: true,
    needsCompensated: false,
    needsVessel: false,
  },
  PRE_BOIL_GRAVITY: {
    unit: "SG",
    method: "HYDROMETER",
    methods: ["HYDROMETER", "REFRACTOMETER", "OTHER"],
    vessel: "KETTLE",
    needsSampleTemperature: true,
    needsCompensated: false,
    needsVessel: true,
  },
  PRE_BOIL_VOLUME: {
    unit: "L",
    method: "SIGHT_GLASS",
    methods: ["SIGHT_GLASS", "GRADUATED", "SCALE", "OTHER"],
    vessel: "KETTLE",
    needsSampleTemperature: true,
    needsCompensated: false,
    needsVessel: true,
  },
  ORIGINAL_GRAVITY: {
    unit: "SG",
    method: "HYDROMETER",
    methods: ["HYDROMETER", "REFRACTOMETER", "OTHER"],
    needsSampleTemperature: true,
    needsCompensated: false,
    needsVessel: false,
  },
  MASH_IN_TEMPERATURE: {
    unit: "degC",
    method: "PROBE",
    methods: ["THERMOMETER", "PROBE", "OTHER"],
    needsSampleTemperature: false,
    needsCompensated: false,
    needsVessel: false,
  },
  MASH_REST_TEMPERATURE: {
    unit: "degC",
    method: "PROBE",
    methods: ["THERMOMETER", "PROBE", "OTHER"],
    needsSampleTemperature: false,
    needsCompensated: false,
    needsVessel: false,
  },
  KNOCKOUT_TEMPERATURE: {
    unit: "degC",
    method: "PROBE",
    methods: ["THERMOMETER", "PROBE", "OTHER"],
    vessel: "RECEIVING",
    needsSampleTemperature: false,
    needsCompensated: false,
    needsVessel: true,
  },
  KNOCKOUT_VOLUME: {
    unit: "L",
    method: "SIGHT_GLASS",
    methods: ["SIGHT_GLASS", "GRADUATED", "SCALE", "OTHER"],
    vessel: "RECEIVING",
    needsSampleTemperature: true,
    needsCompensated: false,
    needsVessel: true,
  },
  PITCH_TEMPERATURE: {
    unit: "degC",
    method: "PROBE",
    methods: ["THERMOMETER", "PROBE", "OTHER"],
    needsSampleTemperature: false,
    needsCompensated: false,
    needsVessel: false,
  },
};

export function sessionCommand(
  expectedRevision: number | undefined,
  extra: Record<string, unknown> = {},
): Record<string, unknown> {
  return {
    operation_id: newOperationId(),
    expected_revision: expectedRevision ?? 0,
    ...extra,
  };
}

export function measurementCommand(
  type: string,
  value: string,
  observed: {
    method: string;
    sample_temperature_c?: string;
    temperature_compensated?: boolean;
    vessel?: string;
    note?: string | null;
    instrument?: string | null;
    entry_method?: string;
  },
): Record<string, unknown> {
  const defaults = MEASUREMENT_CONTEXT[type];
  const payload: Record<string, unknown> = {
    measurement_type: type,
    value,
    unit: defaults?.unit ?? "pH",
    operation_id: newOperationId(),
    method: observed.method,
    entry_method: observed.entry_method ?? "MANUAL",
    note: observed.note ?? null,
    instrument: observed.instrument ?? null,
  };
  if (observed.sample_temperature_c !== undefined && observed.sample_temperature_c !== "") {
    payload.sample_temperature_c = observed.sample_temperature_c;
  }
  if (observed.temperature_compensated !== undefined) {
    payload.temperature_compensated = observed.temperature_compensated;
  }
  if (observed.vessel) payload.vessel = observed.vessel;
  return payload;
}
