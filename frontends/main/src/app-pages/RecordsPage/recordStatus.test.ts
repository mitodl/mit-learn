import type {
  V1LearnerRecord,
  V1LearnerRecordCourse,
  V1LearnerRecordRequirement,
} from "@mitodl/mitxonline-api-axios/v1"
import { EnrollmentStatus } from "../DashboardPage/CoursewareDisplay/model/dashboardViewModel"
import { getRecordCourseStatus, getRecordProgramStatus } from "./recordStatus"

const course = (
  id: number,
  overrides: Partial<V1LearnerRecordCourse> = {},
): V1LearnerRecordCourse => ({
  id,
  title: `Course ${id}`,
  readable_id: `c${id}`,
  reqtype: "Required Courses",
  enrolled: false,
  grade: null,
  certificate: null,
  date_earned: null,
  ...overrides,
})

const node = (
  data: Partial<V1LearnerRecordRequirement["data"]>,
  children?: V1LearnerRecordRequirement[],
): V1LearnerRecordRequirement => ({
  id: Math.random(),
  data: {
    node_type: "course",
    course: null,
    required_program: null,
    program: 1,
    title: "",
    operator: null,
    operator_value: null,
    elective_flag: false,
    description: "",
    ...data,
  },
  children,
})

const record = (
  courses: V1LearnerRecordCourse[],
  requirements: V1LearnerRecordRequirement[],
): V1LearnerRecord => ({
  user: { name: "A", email: "a@example.com" },
  program: { title: "P", readable_id: "p", courses, requirements },
  sharing: [],
  partner_schools: [],
})

describe("getRecordCourseStatus", () => {
  test.each([
    [course(1), EnrollmentStatus.NotEnrolled],
    [course(1, { enrolled: true }), EnrollmentStatus.Enrolled],
    [
      course(1, { enrolled: true, certificate: { uuid: "u", link: "l" } }),
      EnrollmentStatus.Completed,
    ],
    [
      course(1, {
        enrolled: true,
        grade: {
          grade: 0.9,
          grade_percent: 90,
          letter_grade: "A",
          passed: true,
          set_by_admin: false,
        },
      }),
      EnrollmentStatus.Completed,
    ],
  ])("%#", (c, expected) => {
    expect(getRecordCourseStatus(c)).toBe(expected)
  })
})

describe("getRecordProgramStatus", () => {
  const done = { certificate: { uuid: "u", link: "l" } }
  const tree = (op: string, value: string | null) => [
    node({ node_type: "program_root" }, [
      node({ node_type: "operator", operator: op, operator_value: value }, [
        node({ course: 1 }),
        node({ course: 2 }),
      ]),
    ]),
  ]

  test("all_of needs every course", () => {
    const reqs = tree("all_of", null)
    expect(
      getRecordProgramStatus(record([course(1, done), course(2)], reqs)),
    ).toBe(EnrollmentStatus.Enrolled)
    expect(
      getRecordProgramStatus(record([course(1, done), course(2, done)], reqs)),
    ).toBe(EnrollmentStatus.Completed)
  })

  test("min_number_of needs N courses", () => {
    const reqs = tree("min_number_of", "1")
    expect(
      getRecordProgramStatus(record([course(1, done), course(2)], reqs)),
    ).toBe(EnrollmentStatus.Completed)
  })
})
