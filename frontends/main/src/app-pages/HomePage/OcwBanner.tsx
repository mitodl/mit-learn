import React from "react"
import { Container, styled } from "ol-components"
import CtaLink from "@/page-components/CtaLink/CtaLink"
import { OCW_UNIT_HREF } from "./links"

const Strip = styled.aside(({ theme }) => ({
  backgroundColor: theme.custom.colors.white,
  borderTop: `1px solid ${theme.custom.colors.lightGray2}`,
  borderBottom: `1px solid ${theme.custom.colors.lightGray2}`,
  padding: "16px 0",
}))

const Row = styled.div(({ theme }) => ({
  display: "flex",
  alignItems: "center",
  gap: "32px",
  [theme.breakpoints.down("md")]: {
    flexDirection: "column",
    alignItems: "flex-start",
    gap: "8px",
  },
}))

const Text = styled.p(({ theme }) => ({
  flex: "1 0 0",
  ...theme.typography.body1Loose,
  color: theme.custom.colors.darkGray2,
  margin: 0,
  strong: {
    fontWeight: theme.typography.fontWeightBold,
  },
}))

const Cta = styled(CtaLink)({
  flexShrink: 0,
  padding: "10px",
})

/** OpenCourseWare and MITx joining MIT Learn, under the hero. */
const OcwBanner: React.FC = () => (
  <Strip aria-label="MIT OpenCourseWare and MITx">
    <Container>
      <Row>
        <Text>
          <strong>
            MIT OpenCourseWare and MITx are now part of MIT Learn,
          </strong>{" "}
          with the same commitment, since 2001, to sharing MIT knowledge freely.
        </Text>
        <Cta href={OCW_UNIT_HREF}>Our commitment</Cta>
      </Row>
    </Container>
  </Strip>
)

export default OcwBanner
