import React, { useId, useState } from "react"
import { Container, styled } from "ol-components"
import { VisuallyHidden } from "@mitodl/smoot-design"
import {
  RiArrowDownLine,
  RiArrowUpLine,
  RiGraduationCapLine,
  RiTeamLine,
} from "@remixicon/react"
import CtaLink from "@/app-pages/HomePage/CtaLink"
import SectionTitle from "./SectionTitle"
import { ONLINE_COURSES, SELF_STUDY_COURSES } from "./links"

const WAYS = [
  {
    title: "Study Independently",
    Icon: RiGraduationCapLine,
    description: "Open course materials.",
    facts: ["Start anytime", "No account required."],
    cta: "Browse self-study courses",
    href: SELF_STUDY_COURSES,
  },
  {
    title: "Join an Online Course",
    Icon: RiTeamLine,
    description: "Online MIT courses created and taught by department faculty.",
    facts: [
      "Free enrollment",
      "Exercises and assessments",
      "Self-paced or scheduled.",
    ],
    cta: "Browse online courses",
    href: ONLINE_COURSES,
  },
]

const COMPARISON = [
  ["Start", "Anytime", "Anytime or on a scheduled date"],
  ["Account", "Not required to access materials", "Enrollment required"],
  ["Pace", "Your own", "Self-paced or scheduled"],
  [
    "Practice",
    "Published assignments; availability varies",
    "Exercises and assessments; access varies",
  ],
  [
    "Recognition",
    "No certificate",
    "Optional paid certificate where available",
  ],
  ["Reuse", "Check the course's open license", "Check the course's terms"],
]

const Band = styled.section(({ theme }) => ({
  backgroundColor: theme.custom.colors.lightGray1,
  padding: "80px 0",
  [theme.breakpoints.down("sm")]: {
    padding: "32px 0",
  },
}))

const Inner = styled(Container)(({ theme }) => ({
  display: "flex",
  flexDirection: "column",
  gap: "56px",
  [theme.breakpoints.down("sm")]: {
    gap: "24px",
  },
}))

const Header = styled.div(({ theme }) => ({
  display: "flex",
  alignItems: "flex-end",
  gap: "12px",
  [theme.breakpoints.down("md")]: {
    flexDirection: "column",
    alignItems: "flex-start",
  },
}))

const Heading = styled.div({
  flex: "1 0 0",
  display: "flex",
  flexDirection: "column",
  gap: "12px",
})

const Description = styled.p(({ theme }) => ({
  ...theme.typography.body1,
  color: theme.custom.colors.black,
  margin: 0,
  [theme.breakpoints.down("sm")]: {
    ...theme.typography.body2,
  },
}))

const Toggle = styled.button(({ theme }) => ({
  display: "inline-flex",
  alignItems: "center",
  gap: "8px",
  padding: 0,
  border: "none",
  background: "none",
  cursor: "pointer",
  ...theme.typography.subtitle2,
  color: theme.custom.colors.mitRed,
  svg: { width: "18px", height: "18px", flexShrink: 0 },
  "&:hover": { textDecoration: "underline" },
}))

const Body = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "24px",
})

const Ways = styled.div(({ theme }) => ({
  display: "flex",
  gap: "40px",
  [theme.breakpoints.down("md")]: {
    flexDirection: "column",
    gap: "16px",
  },
}))

/** Dark gray along the top for self-study, red for online courses. */
const Way = styled.div(({ theme }) => ({
  flex: "1 0 0",
  display: "flex",
  flexDirection: "column",
  alignItems: "flex-start",
  gap: "16px",
  padding: "32px",
  backgroundColor: theme.custom.colors.white,
  borderTop: `2px solid ${theme.custom.colors.darkGray2}`,
  "& + &": {
    borderTopColor: theme.custom.colors.red,
  },
  [theme.breakpoints.down("sm")]: {
    padding: "16px",
  },
}))

const WayTitle = styled.h3(({ theme }) => ({
  display: "flex",
  alignItems: "center",
  gap: "12px",
  ...theme.typography.h4,
  color: theme.custom.colors.black,
  margin: 0,
  svg: {
    width: "30px",
    height: "30px",
    flexShrink: 0,
    color: theme.custom.colors.mitRed,
  },
  [theme.breakpoints.down("sm")]: {
    ...theme.typography.h5,
  },
}))

const WayText = styled.p(({ theme }) => ({
  ...theme.typography.body1,
  color: theme.custom.colors.black,
  margin: 0,
  [theme.breakpoints.down("sm")]: {
    ...theme.typography.body2,
  },
}))

/** On one line, with dots between, wrapping where needed. */
const Facts = styled.ul(({ theme }) => ({
  display: "flex",
  flexWrap: "wrap",
  ...theme.typography.body1,
  color: theme.custom.colors.black,
  listStyle: "none",
  margin: 0,
  padding: 0,
  "li:not(:last-child)::after": {
    content: '"."',
    padding: "0 8px",
  },
  [theme.breakpoints.down("sm")]: {
    ...theme.typography.body2,
  },
}))

const TableBox = styled.div(({ theme }) => ({
  padding: "24px 32px",
  backgroundColor: theme.custom.colors.white,
  border: `1px solid ${theme.custom.colors.silverGrayLight}`,
  [theme.breakpoints.down("sm")]: {
    padding: "16px",
  },
}))

const Table = styled.table(({ theme }) => ({
  width: "100%",
  borderCollapse: "collapse",
  textAlign: "left",
  color: theme.custom.colors.black,
  "th, td": {
    padding: "16px 32px 16px 0",
    verticalAlign: "middle",
    borderBottom: `1px solid ${theme.custom.colors.silverGrayLight}`,
    "&:last-child": { paddingRight: 0 },
  },
  th: { ...theme.typography.subtitle2 },
  td: { ...theme.typography.body2 },
  "thead th": {
    paddingTop: 0,
    borderBottom: `2px solid ${theme.custom.colors.silverGrayDark}`,
  },
  "th:first-child": { width: "240px" },
  "thead th:nth-child(2)": { width: "412px" },
  [theme.breakpoints.down("md")]: {
    "th, td": { paddingRight: "16px" },
    "th:first-child, thead th:nth-child(2)": { width: "auto" },
  },
}))

const Note = styled.p(({ theme }) => ({
  ...theme.typography.body3,
  color: theme.custom.colors.silverGrayDark,
  margin: 0,
  paddingTop: "16px",
}))

/**
 * Self-study (OpenCourseWare) and online courses, side by side, with a
 * button that shows a table comparing them.
 */
const TwoWaysSection: React.FC = () => {
  const [open, setOpen] = useState(false)
  const comparisonId = useId()
  const ToggleIcon = open ? RiArrowUpLine : RiArrowDownLine
  return (
    <Band>
      <Inner>
        <Header>
          <Heading>
            <SectionTitle>Two ways to study</SectionTitle>
            <Description>
              Both are free to start. They differ in when you start, whether you
              need an account, and what you get at the end.
            </Description>
          </Heading>
          <Toggle
            type="button"
            aria-expanded={open}
            aria-controls={comparisonId}
            onClick={() => setOpen(!open)}
          >
            {open ? "Hide comparison" : "Compare study options"}
            <ToggleIcon aria-hidden />
          </Toggle>
        </Header>
        <Body>
          <Ways>
            {WAYS.map(({ title, Icon, description, facts, cta, href }) => (
              <Way key={title}>
                <WayTitle>
                  <Icon aria-hidden />
                  {title}
                </WayTitle>
                <WayText>{description}</WayText>
                <Facts>
                  {facts.map((fact) => (
                    <li key={fact}>{fact}</li>
                  ))}
                </Facts>
                <CtaLink href={href}>{cta}</CtaLink>
              </Way>
            ))}
          </Ways>
          <TableBox id={comparisonId} hidden={!open}>
            <Table>
              <VisuallyHidden as="caption">
                Self-study and online courses compared
              </VisuallyHidden>
              <thead>
                <tr>
                  <th scope="col">Your experience</th>
                  <th scope="col">Self-study courses</th>
                  <th scope="col">Online courses</th>
                </tr>
              </thead>
              <tbody>
                {COMPARISON.map(([experience, selfStudy, online]) => (
                  <tr key={experience}>
                    <th scope="row">{experience}</th>
                    <td>{selfStudy}</td>
                    <td>{online}</td>
                  </tr>
                ))}
              </tbody>
            </Table>
            <Note>
              Exact materials, assessment access, and certificate options depend
              on the course.
            </Note>
          </TableBox>
        </Body>
      </Inner>
    </Band>
  )
}

export default TwoWaysSection
