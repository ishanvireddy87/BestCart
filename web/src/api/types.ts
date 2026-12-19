// Friendly names for the generated schema. Never edit schema.d.ts by hand: run `npm run types`.
import type { components } from "./schema";

type Schemas = components["schemas"];

export type AnswerRequest = Schemas["AnswerRequest"];
export type CompareRequest = Schemas["CompareRequest"];
export type CompareResponse = Schemas["CompareResponse"];
export type ComparisonRecord = Schemas["ComparisonRecord"];
export type PlatformInfo = Schemas["PlatformInfo"];
export type PlatformOut = Schemas["PlatformOut"];
