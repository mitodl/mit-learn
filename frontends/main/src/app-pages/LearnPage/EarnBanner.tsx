import React from "react"
import { Container, styled } from "ol-components"
import { EARN } from "@/common/urls"
import CtaLink from "@/app-pages/HomePage/CtaLink"

const Band = styled.section(({ theme }) => ({
  backgroundColor: theme.custom.colors.mitRed,
  color: theme.custom.colors.white,
  padding: "32px 0",
}))

const Row = styled(Container)(({ theme }) => ({
  display: "flex",
  alignItems: "center",
  gap: "24px",
  [theme.breakpoints.down("sm")]: {
    flexDirection: "column",
    alignItems: "flex-start",
  },
}))

const Text = styled.div({
  flex: "1 0 0",
  display: "flex",
  flexDirection: "column",
  gap: "8px",
})

const Title = styled.h2(({ theme }) => ({
  ...theme.typography.h4,
  margin: 0,
}))

const Description = styled.p(({ theme }) => ({
  ...theme.typography.body1,
  fontSize: theme.typography.pxToRem(18),
  lineHeight: theme.typography.pxToRem(26),
  margin: 0,
  [theme.breakpoints.down("sm")]: {
    ...theme.typography.body1Loose,
  },
}))

/** The hand-off from Learn's free courses to Earn's credentials. */
const EarnBanner: React.FC = () => (
  <Band>
    <Row>
      <Text>
        <Title>Interested in Earning a Credential?</Title>
        <Description>
          Explore MIT courses and programs that offer certificates and other
          credentials.
        </Description>
      </Text>
      <CtaLink href={EARN} light>
        Browse credentials
      </CtaLink>
    </Row>
  </Band>
)

export default EarnBanner
