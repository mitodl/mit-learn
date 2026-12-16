import React from "react"
import type {
  V1LearnerRecord,
  V1LearnerRecordCourse,
} from "@mitodl/mitxonline-api-axios/v1"
import {
  renderWithProviders,
  screen,
  setMockResponse,
  user,
} from "@/test-utils"
import { urls } from "api/mitxonline-test-utils"
import { makeRequest } from "api/test-utils/mockAxios"
import { LearnerRecordPage } from "./LearnerRecordPage"
import { SharedRecordPage } from "./SharedRecordPage"

const course = (
  overrides: Partial<V1LearnerRecordCourse>,
): V1LearnerRecordCourse => ({
  id: 1,
  title: "Course One",
  readable_id: "c1",
  reqtype: "Required Courses",
  enrolled: true,
  grade: null,
  certificate: null,
  date_earned: null,
  ...overrides,
})

const makeRecord = (
  overrides: Partial<V1LearnerRecord> = {},
): V1LearnerRecord => ({
  user: { name: "Ada Lovelace", email: "ada@example.com" },
  program: {
    title: "Data Science",
    readable_id: "program-v1:MITx+DS",
    courses: [
      course({
        id: 1,
        title: "Passed Course",
        certificate: { uuid: "u", link: "l" },
        grade: {
          grade: 0.91,
          grade_percent: 91,
          letter_grade: "A-",
          passed: true,
          set_by_admin: false,
        },
        date_earned: "2026-03-05T12:00:00Z",
      }),
      course({ id: 2, title: "Started Course" }),
      course({ id: 3, title: "Untouched Course", enrolled: false }),
    ],
    requirements: [],
  },
  sharing: [],
  partner_schools: [{ id: 7, name: "Example University" }],
  ...overrides,
})

describe("LearnerRecordPage", () => {
  test("shows the record with grade, status and date earned", async () => {
    setMockResponse.get(urls.records.learnerRecord(5), makeRecord())
    renderWithProviders(<LearnerRecordPage programId={5} />)

    await screen.findByRole("heading", {
      name: "Data Science - Program Record",
    })
    screen.getByText("Ada Lovelace | ada@example.com")
    const passed = screen.getByRole("row", { name: /Passed Course/ })
    expect(passed).toHaveTextContent("91%")
    expect(passed).toHaveTextContent("A-")
    expect(passed).toHaveTextContent("Completed")
    expect(passed).toHaveTextContent("Mar 5, 2026")
    expect(
      screen.getByRole("row", { name: /Started Course/ }),
    ).toHaveTextContent("In Progress")
    expect(
      screen.getByRole("row", { name: /Untouched Course/ }),
    ).toHaveTextContent("Not Enrolled")
  })

  test("turning sharing on posts the share request", async () => {
    setMockResponse.get(urls.records.learnerRecord(5), makeRecord())
    setMockResponse.post(urls.records.share(5), makeRecord())
    renderWithProviders(<LearnerRecordPage programId={5} />)

    await user.click(await screen.findByRole("button", { name: "Share" }))
    await user.click(screen.getByRole("button", { name: /Turn on/ }))

    expect(makeRequest).toHaveBeenCalledWith(
      expect.objectContaining({
        method: "post",
        url: urls.records.share(5),
      }),
    )
  })

  test("shows the link when an anonymous share is active", async () => {
    setMockResponse.get(
      urls.records.learnerRecord(5),
      makeRecord({
        sharing: [
          {
            share_uuid: "abc-123",
            created_on: "",
            updated_on: "",
            is_active: true,
            user: 1,
            program: 5,
            partner_school: null,
          },
        ],
      }),
    )
    renderWithProviders(<LearnerRecordPage programId={5} />)

    await user.click(await screen.findByRole("button", { name: "Share" }))
    expect(screen.getByLabelText("Link")).toHaveValue(
      `${window.location.origin}/records/shared/abc-123`,
    )
  })
})

describe("SharedRecordPage", () => {
  test("shows the record without any sharing controls", async () => {
    setMockResponse.get(urls.records.sharedLearnerRecord("abc"), makeRecord())
    renderWithProviders(<SharedRecordPage uuid="abc" />)

    await screen.findByText("Data Science")
    screen.getByText("Ada Lovelace | ada@example.com")
    expect(screen.queryByRole("button", { name: "Share" })).toBeNull()
  })
})
