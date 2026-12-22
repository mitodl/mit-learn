import { setMockResponse } from "api/test-utils"
import { urls as mitxUrls } from "api/mitxonline-test-utils"
import { checkEnrollmentCompliance } from "./complianceCheck"

describe("checkEnrollmentCompliance", () => {
  const target = { type: "program" as const, id: 9 }
  const eligibilityUrl = mitxUrls.enrollmentEligibility.program(9)
  const eligibility = (reasonCode: string | null, missingFields: string[]) => ({
    enrollable: reasonCode === null,
    reason_code: reasonCode,
    missing_fields: missingFields,
  })

  test("is eligible when the learner may enroll", async () => {
    setMockResponse.post(eligibilityUrl, eligibility(null, []))
    await expect(checkEnrollmentCompliance(target)).resolves.toEqual({
      kind: "eligible",
    })
  })

  test("names the rejected fields the compliance form collects", async () => {
    setMockResponse.post(
      eligibilityUrl,
      eligibility("CS_701", ["last_name", "email"]),
    )
    await expect(checkEnrollmentCompliance(target)).resolves.toEqual({
      kind: "fields",
      fields: ["last_name"],
    })
  })

  test("is eligible when no rejected field is one the compliance form collects", async () => {
    setMockResponse.post(eligibilityUrl, eligibility("CS_701", ["email"]))
    await expect(checkEnrollmentCompliance(target)).resolves.toEqual({
      kind: "eligible",
    })
  })

  test("is declined on a CS_700 rejection", async () => {
    setMockResponse.post(eligibilityUrl, eligibility("CS_700", []))
    await expect(checkEnrollmentCompliance(target)).resolves.toEqual({
      kind: "declined",
    })
  })

  test("is eligible when the check fails", async () => {
    setMockResponse.post(eligibilityUrl, null, { code: 500 })
    await expect(checkEnrollmentCompliance(target)).resolves.toEqual({
      kind: "eligible",
    })
  })
})
