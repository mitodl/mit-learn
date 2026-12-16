import type {
  V1LearnerRecord,
  V1LearnerRecordCourse,
  V1LearnerRecordRequirement,
} from "@mitodl/mitxonline-api-axios/v1"
import { EnrollmentStatus } from "../DashboardPage/CoursewareDisplay/model/dashboardViewModel"

/** Same rule as the dashboard: a certificate or a passing grade completes a course. */
const getRecordCourseStatus = (
  course: V1LearnerRecordCourse,
): EnrollmentStatus => {
  if (course.certificate || course.grade?.passed) {
    return EnrollmentStatus.Completed
  }
  return course.enrolled
    ? EnrollmentStatus.Enrolled
    : EnrollmentStatus.NotEnrolled
}

const nodeIsMet = (
  node: V1LearnerRecordRequirement,
  completedCourseIds: Set<number>,
): boolean => {
  const { data } = node
  if (data.node_type === "course") {
    return data.course !== null && completedCourseIds.has(data.course)
  }
  const children = node.children ?? []
  // A nested program requirement is not in the record; treat it as unmet.
  if (data.node_type === "operator" && data.operator === "min_number_of") {
    const needed = parseInt(data.operator_value ?? "", 10)
    return (
      children.filter((child) => nodeIsMet(child, completedCourseIds)).length >=
      needed
    )
  }
  return (
    children.length > 0 &&
    children.every((child) => nodeIsMet(child, completedCourseIds))
  )
}

/** Completed once every requirement in the program's tree is met. */
const getRecordProgramStatus = (record: V1LearnerRecord): EnrollmentStatus => {
  const completedCourseIds = new Set(
    record.program.courses
      .filter((c) => getRecordCourseStatus(c) === EnrollmentStatus.Completed)
      .map((c) => c.id),
  )
  const roots = record.program.requirements
  const met =
    roots.length > 0 && roots.every((n) => nodeIsMet(n, completedCourseIds))
  return met ? EnrollmentStatus.Completed : EnrollmentStatus.Enrolled
}

export { getRecordCourseStatus, getRecordProgramStatus }
