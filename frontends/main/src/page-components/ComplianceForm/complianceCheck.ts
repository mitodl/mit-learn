import { checkEnrollmentEligibility } from "api/mitxonline-hooks/enrollment"
import type { EnrollmentTarget } from "api/mitxonline-hooks/enrollment"
import { editableComplianceFields } from "./complianceFields"
import type { ComplianceField } from "./complianceFields"

/** What an export compliance check asks of the learner. */
type ComplianceCheckResult =
  /** Nothing, including when the check couldn't answer. */
  | { kind: "eligible" }
  /** To fix `fields`, which the compliance form collects (CS_701). */
  | { kind: "fields"; fields: ComplianceField[] }
  /** Nothing they can fix: the check declined them (CS_700). */
  | { kind: "declined" }

/**
 * Runs the export compliance check for `target` (the enrollment eligibility
 * endpoint). Never rejects: a check that can't answer (e.g. throttled, or
 * offline) is `eligible`, since checkout runs the same check. So is a CS_701
 * naming only fields the compliance form doesn't collect.
 */
const checkEnrollmentCompliance = async (
  target: EnrollmentTarget,
): Promise<ComplianceCheckResult> => {
  try {
    const eligibility = await checkEnrollmentEligibility(target)
    if (eligibility.reason_code === "CS_700") return { kind: "declined" }
    const fields =
      eligibility.reason_code === "CS_701"
        ? editableComplianceFields(eligibility.missing_fields ?? [])
        : []
    return fields.length > 0 ? { kind: "fields", fields } : { kind: "eligible" }
  } catch {
    return { kind: "eligible" }
  }
}

export { checkEnrollmentCompliance }
export type { ComplianceCheckResult }
