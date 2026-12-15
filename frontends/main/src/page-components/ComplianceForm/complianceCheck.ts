import type { ComplianceField } from "./complianceFields"

/** What an export compliance check asks of the learner. */
type ComplianceCheckResult =
  /** Nothing, including when the check couldn't answer. */
  | { kind: "eligible" }
  /** To fix `fields`, which the compliance form collects (CS_701). */
  | { kind: "fields"; fields: ComplianceField[] }
  /** Nothing they can fix: the check declined them (CS_700). */
  | { kind: "declined" }

export type { ComplianceCheckResult }
