import React from "react"
import { styled, Typography } from "ol-components"
import type { V1LearnerRecord } from "@mitodl/mitxonline-api-axios/v1"
import { EnrollmentStatus } from "../DashboardPage/CoursewareDisplay/model/dashboardViewModel"
import { getRecordCourseStatus, getRecordProgramStatus } from "./recordStatus"

const STATUS_LABEL: Record<EnrollmentStatus, string> = {
  [EnrollmentStatus.Completed]: "Completed",
  [EnrollmentStatus.Enrolled]: "In Progress",
  [EnrollmentStatus.NotEnrolled]: "Not Enrolled",
}

const Card = styled.section(({ theme }) => ({
  background: theme.custom.colors.white,
  border: `1px solid ${theme.custom.colors.lightGray2}`,
  borderRadius: "8px",
  padding: "24px",
}))

const CardHeader = styled.div({
  display: "flex",
  alignItems: "center",
  justifyContent: "space-between",
  gap: "16px",
})

const Badge = styled.span<{ $status: EnrollmentStatus }>(
  ({ theme, $status }) => ({
    ...theme.typography.subtitle3,
    padding: "2px 8px",
    borderRadius: "4px",
    whiteSpace: "nowrap",
    color: theme.custom.colors.white,
    background:
      $status === EnrollmentStatus.Completed
        ? theme.custom.colors.green
        : theme.custom.colors.silverGrayDark,
  }),
)

const Table = styled.table(({ theme }) => ({
  width: "100%",
  borderCollapse: "collapse",
  marginTop: "24px",
  "th, td": {
    textAlign: "left",
    padding: "12px 8px",
    borderBottom: `1px solid ${theme.custom.colors.lightGray2}`,
  },
}))

const formatDate = (iso: string | null) =>
  iso
    ? new Date(iso).toLocaleDateString("en-US", {
        year: "numeric",
        month: "short",
        day: "numeric",
      })
    : "--"

const RecordView: React.FC<{ record: V1LearnerRecord }> = ({ record }) => {
  const { user, program } = record
  const programStatus = getRecordProgramStatus(record)
  return (
    <Card>
      <CardHeader>
        <Typography variant="h5">MIT Learn Program Record</Typography>
        <Badge $status={programStatus}>{STATUS_LABEL[programStatus]}</Badge>
      </CardHeader>
      <Typography variant="h4" component="h2" mt="16px">
        {program.title}
      </Typography>
      <Typography variant="body1">
        {user.name} | {user.email}
      </Typography>
      <Table>
        <thead>
          <tr>
            <th scope="col">Course Name</th>
            <th scope="col">Highest Grade %</th>
            <th scope="col">Letter Grade</th>
            <th scope="col">Status</th>
            <th scope="col">Date Earned</th>
          </tr>
        </thead>
        <tbody>
          {program.courses.map((course) => {
            const status = getRecordCourseStatus(course)
            return (
              <tr key={course.id}>
                <th scope="row">{course.title}</th>
                <td>
                  {course.grade
                    ? `${Math.round(course.grade.grade_percent)}%`
                    : "--"}
                </td>
                <td>{course.grade?.letter_grade ?? "--"}</td>
                <td>{STATUS_LABEL[status]}</td>
                <td>{formatDate(course.date_earned)}</td>
              </tr>
            )
          })}
        </tbody>
      </Table>
    </Card>
  )
}

export { RecordView, STATUS_LABEL }
