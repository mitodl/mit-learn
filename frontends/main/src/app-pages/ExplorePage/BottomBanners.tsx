import React from "react"
import Link from "next/link"
import { Container, styled } from "ol-components"
import { ButtonLink } from "@mitodl/smoot-design"
import { RiArrowRightLine } from "@remixicon/react"
import { ABOUT, SEARCH_FREE_COURSE, querifiedSearchUrl } from "@/common/urls"
import { CtaLink } from "./SectionHeader"

/** OCW's learning materials, the ones with licenses for reuse. */
const SEARCH_TEACHING_RESOURCES = querifiedSearchUrl({
  offered_by: "ocw",
  resource_type_group: "learning_material",
})
/** OCW's terms of use, which say how to cite and reuse its materials. */
const OCW_CITATION_URL = "https://ocw.mit.edu/pages/privacy-and-terms-of-use/"

const Educators = styled.section(({ theme }) => ({
  display: "flex",
  alignItems: "center",
  justifyContent: "space-between",
  gap: "40px",
  padding: "88px 0 88px",
  [theme.breakpoints.down("md")]: {
    flexDirection: "column",
    alignItems: "flex-start",
    gap: "24px",
    padding: "48px 0",
  },
}))

const EducatorsTitle = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "8px",
  flexShrink: 0,
  maxWidth: "300px",
})

const Kicker = styled.p(({ theme }) => ({
  ...theme.typography.subtitle2,
  color: theme.custom.colors.mitRed,
  margin: 0,
}))

const Heading = styled.h2(({ theme }) => ({
  ...theme.typography.h3,
  color: theme.custom.colors.darkGray2,
  margin: 0,
}))

const EducatorsText = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "8px",
  maxWidth: "501px",
})

const Body = styled.p(({ theme }) => ({
  ...theme.typography.subtitle1,
  lineHeight: 1.5,
  color: theme.custom.colors.darkGray1,
  margin: 0,
}))

const Note = styled.p(({ theme }) => ({
  ...theme.typography.subtitle3,
  color: theme.custom.colors.silverGrayDark,
  margin: 0,
}))

const EducatorsLinks = styled.div({
  display: "flex",
  flexDirection: "column",
  alignItems: "flex-start",
  gap: "24px",
  flexShrink: 0,
})

const Commitment = styled.section(({ theme }) => ({
  backgroundColor: theme.custom.colors.mitRed,
  color: theme.custom.colors.white,
}))

const CommitmentInner = styled.div(({ theme }) => ({
  display: "flex",
  alignItems: "center",
  gap: "80px",
  padding: "56px 0",
  [theme.breakpoints.down("lg")]: {
    gap: "40px",
  },
  [theme.breakpoints.down("md")]: {
    flexDirection: "column",
    alignItems: "stretch",
    gap: "24px",
    padding: "40px 0",
  },
}))

const CommitmentTitle = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "8px",
  flexShrink: 0,
})

const CommitmentHeading = styled.h2(({ theme }) => ({
  ...theme.typography.h3,
  margin: 0,
}))

const CommitmentSubtitle = styled.p(({ theme }) => ({
  ...theme.typography.subtitle2,
  margin: 0,
}))

const Boxes = styled.div(({ theme }) => ({
  flex: "1 0 0",
  display: "grid",
  gridTemplateColumns: "repeat(2, minmax(0, 1fr))",
  gap: "24px",
  [theme.breakpoints.down("sm")]: {
    gridTemplateColumns: "minmax(0, 1fr)",
    gap: "16px",
  },
}))

/** A bordered link box, the arrow at its right edge. */
const BoxLink = styled(Link)(({ theme }) => ({
  ...theme.typography.subtitle2,
  display: "flex",
  alignItems: "center",
  justifyContent: "space-between",
  gap: "8px",
  minHeight: "80px",
  padding: "0 32px",
  border: `1px solid ${theme.custom.colors.red}`,
  color: theme.custom.colors.white,
  textDecoration: "none",
  svg: { width: "18px", height: "18px", flexShrink: 0 },
  "&:hover": { borderColor: theme.custom.colors.white },
}))

/**
 * The end of the Explore page: a banner for educators, then MIT Learn's
 * commitment to open education. Fixed content.
 */
const BottomBanners: React.FC = () => (
  <>
    <Container>
      <Educators aria-labelledby="explore-educators-title">
        <EducatorsTitle>
          <Kicker>For educators</Kicker>
          <Heading id="explore-educators-title">
            Bring MIT into your classroom
          </Heading>
        </EducatorsTitle>
        <EducatorsText>
          <Body>
            Use and adapt open textbooks, lecture notes, assignments, and other
            MIT teaching materials.
          </Body>
          <Note>
            Check each resource&rsquo;s license for reuse and attribution terms.
          </Note>
        </EducatorsText>
        <EducatorsLinks>
          <ButtonLink href={SEARCH_TEACHING_RESOURCES} variant="bordered">
            Browse teaching resources
          </ButtonLink>
          <CtaLink href={OCW_CITATION_URL}>
            How to cite MIT open educational resources
            <RiArrowRightLine aria-hidden />
          </CtaLink>
        </EducatorsLinks>
      </Educators>
    </Container>
    <Commitment aria-labelledby="explore-commitment-title">
      <Container>
        <CommitmentInner>
          <CommitmentTitle>
            <CommitmentHeading id="explore-commitment-title">
              MIT knowledge, open to the world
            </CommitmentHeading>
            <CommitmentSubtitle>
              Continuing the open education mission of MIT OpenCourseWare and
              MITx
            </CommitmentSubtitle>
          </CommitmentTitle>
          <Boxes>
            <BoxLink href={ABOUT}>
              Our commitment
              <RiArrowRightLine aria-hidden />
            </BoxLink>
            <BoxLink href={SEARCH_FREE_COURSE}>
              <span>
                Ready to study a topic in depth?
                <br />
                Find a free MIT course
              </span>
              <RiArrowRightLine aria-hidden />
            </BoxLink>
          </Boxes>
        </CommitmentInner>
      </Container>
    </Commitment>
  </>
)

export default BottomBanners
