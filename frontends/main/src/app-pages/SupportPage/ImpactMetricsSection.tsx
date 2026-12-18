import React from "react"
import { styled } from "ol-components"
import { Section, SectionInner } from "./SectionLayout"

const Inner = styled(SectionInner)(({ theme }) => ({
  display: "flex",
  flexDirection: "column",
  gap: "40px",
  textAlign: "center",
  color: theme.custom.colors.darkGray2,
  [theme.breakpoints.down("sm")]: {
    gap: "24px",
  },
}))

const Header = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "16px",
})

/** Larger than the other section titles: this one is a statement. */
const Title = styled.h2(({ theme }) => ({
  ...theme.typography.h1,
  margin: 0,
  [theme.breakpoints.down("md")]: {
    ...theme.typography.h2,
  },
  [theme.breakpoints.down("sm")]: {
    ...theme.typography.h3,
  },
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

const Metrics = styled.dl(({ theme }) => ({
  display: "flex",
  justifyContent: "center",
  gap: "32px",
  margin: 0,
  [theme.breakpoints.down("sm")]: {
    gap: "16px",
  },
}))

const Metric = styled.div(({ theme }) => ({
  display: "flex",
  flexDirection: "column-reverse",
  padding: "32px 48px",
  border: `1px solid ${theme.custom.colors.silverGray}`,
  borderRadius: "4px",
  [theme.breakpoints.down("sm")]: {
    flex: "1 1 0",
    minWidth: 0,
    padding: "16px",
  },
}))

const Value = styled.dd(({ theme }) => ({
  ...theme.typography.h1,
  margin: 0,
  [theme.breakpoints.down("sm")]: {
    ...theme.typography.h3,
  },
}))

const Label = styled.dt(({ theme }) => ({
  ...theme.typography.h5,
  [theme.breakpoints.down("sm")]: {
    ...theme.typography.subtitle2,
    fontWeight: theme.typography.fontWeightBold,
  },
}))

const METRICS = [
  { value: "12,000+", label: "Free MIT learning resources" },
  { value: "9.3M+", label: "Learners using Open resources" },
]

/** dt must precede dd, so the label comes first and column-reverse lifts the value above it. */
const ImpactMetricsSection: React.FC = () => (
  <Section>
    <Inner>
      <Header>
        <Title>Opening education to the world.</Title>
        <Description>
          See the reach of MIT Open Learning—and the people and programs behind
          the numbers.
        </Description>
      </Header>
      <Metrics>
        {METRICS.map(({ value, label }) => (
          <Metric key={label}>
            <Label>{label}</Label>
            <Value>{value}</Value>
          </Metric>
        ))}
      </Metrics>
    </Inner>
  </Section>
)

export default ImpactMetricsSection
