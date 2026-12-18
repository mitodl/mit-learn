import React from "react"
import { Container, styled } from "ol-components"
import { ButtonLink } from "@mitodl/smoot-design"
import { RiArrowRightLine } from "@remixicon/react"
import { ABOUT, SUPPORT } from "@/common/urls"

/** A band of its own on larger screens; part of the hero on phones. */
const Strip = styled.aside(({ theme }) => ({
  backgroundColor: theme.custom.colors.white,
  borderTop: `1px solid ${theme.custom.colors.lightGray2}`,
  borderBottom: `1px solid ${theme.custom.colors.lightGray2}`,
  padding: "40px 0",
  [theme.breakpoints.down("sm")]: {
    border: "none",
    padding: "0 0 32px",
  },
}))

const Row = styled.div(({ theme }) => ({
  display: "flex",
  flexWrap: "wrap",
  alignItems: "center",
  gap: "24px 32px",
  [theme.breakpoints.down("sm")]: {
    flexDirection: "column",
    alignItems: "stretch",
    gap: "24px",
  },
}))

/**
 * Its bold first sentence is a line of its own, except on phones. At 454px
 * that sentence fits on one line, so narrower rows wrap the buttons instead.
 */
const Text = styled.p(({ theme }) => ({
  flex: "1 1 454px",
  maxWidth: "454px",
  ...theme.typography.body2Loose,
  color: theme.custom.colors.darkGray2,
  margin: 0,
  strong: {
    display: "block",
    ...theme.typography.subtitle1,
    fontWeight: theme.typography.fontWeightBold,
    lineHeight: 1.5,
  },
  [theme.breakpoints.down("sm")]: {
    flex: "none",
    maxWidth: "none",
    strong: { display: "inline" },
  },
}))

const Stats = styled.div({
  display: "flex",
  gap: "32px",
})

const Stat = styled.p(({ theme }) => ({
  margin: 0,
  whiteSpace: "nowrap",
  "& + &": {
    paddingLeft: "32px",
    borderLeft: `1px solid ${theme.custom.colors.lightGray2}`,
  },
}))

const StatValue = styled.span(({ theme }) => ({
  display: "block",
  ...theme.typography.h4,
  color: theme.custom.colors.darkGray2,
  marginBottom: "4px",
}))

const StatLabel = styled.span(({ theme }) => ({
  display: "block",
  ...theme.typography.body3,
  color: theme.custom.colors.silverGrayDark,
}))

/** The design's buttons are bordered, in the primary text color. */
const Links = styled.div(({ theme }) => ({
  display: "flex",
  gap: "16px",
  a: { color: theme.custom.colors.darkGray2 },
  [theme.breakpoints.down("sm")]: {
    flexDirection: "column",
    a: { width: "100%" },
  },
}))

const OPEN_SINCE = 2001

/** In UTC, so the server's render and the browser's agree. */
const yearsOpen = () => new Date().getUTCFullYear() - OPEN_SINCE

/**
 * OpenCourseWare and MITx joining MIT Learn, with the open-education stats.
 * The course count is copy, not a live count.
 */
const OpenEducationStrip: React.FC = () => (
  <Strip aria-label="Open education at MIT">
    <Container>
      <Row>
        <Text>
          <strong>
            MIT OpenCourseWare and MITx are now part of MIT Learn:
          </strong>{" "}
          the same commitment, since {OPEN_SINCE}, to sharing MIT knowledge
          freely.
        </Text>
        <Stats>
          <Stat>
            <StatValue>{yearsOpen()} years</StatValue>
            <StatLabel>of open education</StatLabel>
          </Stat>
          <Stat>
            <StatValue>2,700+</StatValue>
            <StatLabel>free courses</StatLabel>
          </Stat>
        </Stats>
        <Links>
          <ButtonLink
            variant="bordered"
            href={ABOUT}
            endIcon={<RiArrowRightLine aria-hidden />}
          >
            Our commitment to open learning
          </ButtonLink>
          <ButtonLink
            variant="bordered"
            href={SUPPORT}
            endIcon={<RiArrowRightLine aria-hidden />}
          >
            Support our mission
          </ButtonLink>
        </Links>
      </Row>
    </Container>
  </Strip>
)

export default OpenEducationStrip
