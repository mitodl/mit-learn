import React from "react"
import Image from "next/image"
import { styled } from "ol-components"
import { RiArrowRightLine } from "@remixicon/react"
import { Section, SectionInner, SectionTitle } from "./SectionLayout"
import { IMPACT_REPORT_URLS } from "./links"

const REPORT_COVER_MOBILE_RATIO = "368 / 210"
const COMPACT_TEXT_MIN_WIDTH = "206px"
/**
 * Below this width the featured report goes above the other two, as on
 * tablets: beside it, their covers would be too narrow for the cover text and
 * the "View Impact Report" link on one line.
 */
const ONE_COLUMN = 1040

const Inner = styled(SectionInner)(({ theme }) => ({
  display: "flex",
  flexDirection: "column",
  gap: "40px",
  [theme.breakpoints.down("sm")]: {
    gap: "24px",
  },
}))

const Header = styled.div(({ theme }) => ({
  display: "flex",
  flexDirection: "column",
  gap: "8px",
  color: theme.custom.colors.darkGray2,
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

const Cards = styled.div(({ theme }) => ({
  display: "flex",
  gap: "40px",
  [theme.breakpoints.down(ONE_COLUMN)]: {
    flexDirection: "column",
    gap: "16px",
  },
  [theme.breakpoints.down("sm")]: {
    gap: "24px",
  },
}))

const Others = styled.div(({ theme }) => ({
  flex: "556 1 0",
  minWidth: 0,
  display: "flex",
  flexDirection: "column",
  gap: "16px",
  [theme.breakpoints.down("sm")]: {
    gap: "24px",
  },
}))

/** The whole card is the link; its title names the report. */
const Card = styled.a(({ theme }) => ({
  display: "flex",
  overflow: "hidden",
  backgroundColor: theme.custom.colors.white,
  border: `1px solid ${theme.custom.colors.lightGray2}`,
  borderRadius: "8px",
  color: theme.custom.colors.darkGray2,
  "&:hover .view-report": {
    textDecoration: "underline",
  },
  [theme.breakpoints.down("sm")]: {
    flexDirection: "column",
  },
}))

const FeaturedCard = styled(Card)(({ theme }) => ({
  flex: "680 1 0",
  minWidth: 0,
  flexDirection: "column",
  [theme.breakpoints.down(ONE_COLUMN)]: {
    flex: "none",
  },
}))

type CoverSize = "featured" | "compact"
type CoverColor = "mitRed" | "darkGray1" | "darkGray2"

/**
 * A drawn cover in the report's colour: the Open Learning lockup, the title,
 * the underlined year, and an illustration in one corner. Its height comes
 * from the row beside it on desktop; elsewhere it keeps the design's
 * proportions: 679×372 (featured) or 350×234 (compact), 368×210 on phones.
 */
const Cover = styled("div", {
  shouldForwardProp: (prop) => prop !== "size" && prop !== "background",
})<{ size: CoverSize; background: CoverColor }>(
  ({ theme, size, background }) => ({
    position: "relative",
    overflow: "hidden",
    display: "flex",
    flexDirection: "column",
    alignItems: "flex-start",
    backgroundColor: theme.custom.colors[background],
    color: theme.custom.colors.white,
    whiteSpace: "nowrap",
    ...(size === "featured"
      ? {
          flex: 1,
          minHeight: "370px",
          gap: "48px",
          padding: "40px 56px",
          [theme.breakpoints.down(ONE_COLUMN)]: {
            flex: "none",
            minHeight: 0,
            aspectRatio: "679 / 372",
          },
        }
      : {
          flex: "0 1 350px",
          minWidth: 0,
          alignSelf: "flex-start",
          aspectRatio: "350 / 234",
          justifyContent: "space-between",
          padding: "24px",
        }),
    [theme.breakpoints.down("sm")]: {
      flex: "none",
      alignSelf: "stretch",
      aspectRatio: REPORT_COVER_MOBILE_RATIO,
      justifyContent: "space-between",
      gap: 0,
      padding: "24px",
    },
  }),
)

/** Keeps the text above the illustration where they overlap. */
const CoverContent = styled.div({
  position: "relative",
})

const Lockup = styled(CoverContent)({
  display: "flex",
  alignItems: "center",
  gap: "12px",
})

/** The design's thin rule between the MIT logo and "Open Learning". */
const LockupDivider = styled.span({
  alignSelf: "stretch",
  borderLeft: "1px solid rgba(255, 255, 255, 0.35)",
})

const LockupText = styled.span(({ theme }) => ({
  ...theme.typography.subtitle3,
  fontWeight: theme.typography.fontWeightBold,
  lineHeight: "normal",
  display: "flex",
  flexDirection: "column",
}))

const CoverTitle = styled(CoverContent)({
  display: "flex",
  flexDirection: "column",
})

/** "MIT Open Learning", above the larger "Impact Report". */
const CoverKicker = styled("span", {
  shouldForwardProp: (prop) => prop !== "size",
})<{ size: CoverSize }>(({ theme, size }) => ({
  ...(size === "featured"
    ? theme.typography.h4
    : { ...theme.typography.subtitle1, lineHeight: 1.5 }),
  [theme.breakpoints.down("sm")]: {
    ...theme.typography.subtitle1,
    lineHeight: 1.5,
  },
}))

const CoverHeading = styled("span", {
  shouldForwardProp: (prop) => prop !== "size",
})<{ size: CoverSize }>(({ theme, size }) => ({
  ...(size === "featured" ? theme.typography.h1 : theme.typography.h4),
  [theme.breakpoints.down("sm")]: {
    ...theme.typography.h4,
  },
}))

const CoverYear = styled(CoverContent, {
  shouldForwardProp: (prop) => prop !== "size",
})<{ size: CoverSize }>(({ theme, size }) => ({
  ...(size === "featured" ? theme.typography.h2 : theme.typography.h5),
  borderBottom: `1px solid ${theme.custom.colors.brightRed}`,
  [theme.breakpoints.down("sm")]: {
    ...theme.typography.h5,
  },
}))

/**
 * Where each year's illustration sits on its cover, as fractions of the
 * cover so it scales with it. 2026's squares fill the featured cover's
 * bottom-right corner; the others are placed as on their compact covers and
 * may run off the edge, which the cover clips.
 */
const ILLUSTRATION_STYLES: Record<
  ReportYear,
  { width: number; height: number; style: React.CSSProperties }
> = {
  2026: {
    width: 162,
    height: 162,
    style: { right: 0, bottom: 0, transform: "scaleX(-1)" },
  },
  2025: {
    width: 145,
    height: 143,
    style: { left: "70.3%", top: "42.3%", width: "41.4%" },
  },
  2024: {
    width: 268,
    height: 143,
    style: {
      left: "63.4%",
      top: "31.8%",
      width: "76.4%",
      transform: "rotate(180deg)",
    },
  },
}

const Illustration = styled(Image)({
  position: "absolute",
  height: "auto",
  pointerEvents: "none",
})

const FeaturedText = styled.div(({ theme }) => ({
  display: "flex",
  flexDirection: "column",
  gap: "16px",
  padding: "24px 32px",
  [theme.breakpoints.down("sm")]: {
    padding: "16px",
  },
}))

const CompactText = styled.div(({ theme }) => ({
  flex: `1 0 ${COMPACT_TEXT_MIN_WIDTH}`,
  minWidth: 0,
  display: "flex",
  flexDirection: "column",
  justifyContent: "space-between",
  gap: "16px",
  padding: "16px 24px",
  [theme.breakpoints.down("sm")]: {
    flex: "none",
    justifyContent: "flex-start",
    padding: "16px",
  },
}))

const FeaturedTitle = styled.h3(({ theme }) => ({
  ...theme.typography.h4,
  margin: 0,
  [theme.breakpoints.down("sm")]: {
    ...theme.typography.h5,
  },
}))

const CompactTitle = styled.h3(({ theme }) => ({
  ...theme.typography.h5,
  color: theme.custom.colors.black,
  margin: 0,
  [theme.breakpoints.down("sm")]: {
    color: theme.custom.colors.darkGray2,
  },
}))

const ViewReport = styled.span(({ theme }) => ({
  ...theme.typography.subtitle2,
  display: "inline-flex",
  alignItems: "center",
  alignSelf: "flex-start",
  gap: "8px",
  whiteSpace: "nowrap",
  color: theme.custom.colors.mitRed,
  svg: {
    width: "18px",
    height: "18px",
  },
}))

type ReportYear = keyof typeof IMPACT_REPORT_URLS

const ReportCover: React.FC<{ year: ReportYear; size: CoverSize }> = ({
  year,
  size,
}) => {
  const illustration = ILLUSTRATION_STYLES[year]
  return (
    // Decorative: the card's heading already names the report.
    <Cover
      aria-hidden
      data-testid={`report-cover-${year}`}
      size={size}
      background={REPORT_COLORS[year]}
    >
      <Illustration
        src={`/images/support/report-${year}-illustration.svg`}
        alt=""
        width={illustration.width}
        height={illustration.height}
        style={illustration.style}
      />
      <Lockup>
        <Image
          src="/images/support/report-mit-logo.svg"
          alt=""
          width={32}
          height={16}
        />
        <LockupDivider />
        <LockupText>
          <span>Open</span>
          <span>Learning</span>
        </LockupText>
      </Lockup>
      <CoverTitle>
        <CoverKicker size={size}>MIT Open Learning</CoverKicker>
        <CoverHeading size={size}>Impact Report</CoverHeading>
      </CoverTitle>
      <CoverYear size={size}>{year}</CoverYear>
    </Cover>
  )
}

/** Newest in MIT red, then the two dark grays, as in the design. */
const REPORT_COLORS: Record<ReportYear, CoverColor> = {
  2026: "mitRed",
  2025: "darkGray1",
  2024: "darkGray2",
}

const REPORTS = ([2026, 2025, 2024] as const).map((year) => ({
  year,
  title: `MIT Open Learning Impact Report - ${year}`,
  href: IMPACT_REPORT_URLS[year],
}))

const newTab = { target: "_blank", rel: "noopener noreferrer" }

const ImpactReportsSection: React.FC = () => {
  const [featured, ...others] = REPORTS
  return (
    <Section>
      <Inner>
        <Header>
          <SectionTitle>Explore Open Learning's impact reports</SectionTitle>
          <Description>
            Selected recent editions, showing the people, programs, and
            initiatives expanding access to MIT education.
          </Description>
        </Header>
        <Cards>
          <FeaturedCard href={featured.href} {...newTab}>
            <ReportCover year={featured.year} size="featured" />
            <FeaturedText>
              <FeaturedTitle>{featured.title}</FeaturedTitle>
              <ViewReport className="view-report">
                View Impact Report
                <RiArrowRightLine aria-hidden />
              </ViewReport>
            </FeaturedText>
          </FeaturedCard>
          <Others>
            {others.map((report) => (
              <Card key={report.href} href={report.href} {...newTab}>
                <ReportCover year={report.year} size="compact" />
                <CompactText>
                  <CompactTitle>{report.title}</CompactTitle>
                  <ViewReport className="view-report">
                    View Impact Report
                    <RiArrowRightLine aria-hidden />
                  </ViewReport>
                </CompactText>
              </Card>
            ))}
          </Others>
        </Cards>
      </Inner>
    </Section>
  )
}

export default ImpactReportsSection
