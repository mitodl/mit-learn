import React from "react"
import Image from "next/image"
import { styled } from "ol-components"
import { externalLinkProps } from "@/common/utils"
import CcIcon from "@/public/images/icons/creative-commons/cc.svg"
import CcByIcon from "@/public/images/icons/creative-commons/cc-by.svg"
import CcNcIcon from "@/public/images/icons/creative-commons/cc-nc.svg"
import CcSaIcon from "@/public/images/icons/creative-commons/cc-sa.svg"

const Card = styled.div(({ theme }) => ({
  display: "flex",
  alignItems: "center",
  justifyContent: "center",
  gap: "16px",
  marginTop: "40px",
  // 24px in the design, which draws the 1px border inside the card
  padding: "23px",
  backgroundColor: theme.custom.colors.white,
  border: `1px solid ${theme.custom.colors.lightGray2}`,
  borderRadius: "8px",
  [theme.breakpoints.down("sm")]: {
    flexDirection: "column",
    alignItems: "flex-start",
    marginTop: "32px",
    padding: "15px",
  },
}))

const Text = styled.p(({ theme }) => ({
  ...theme.typography.body2,
  color: theme.custom.colors.darkGray2,
  margin: 0,
  a: {
    color: "inherit",
    textDecoration: "underline",
    textDecorationSkipInk: "none",
    textDecorationThickness: "from-font",
    textUnderlinePosition: "from-font",
  },
}))

const Icons = styled.div({
  display: "flex",
  gap: "12px",
  flexShrink: 0,
})

const ICONS = { cc: CcIcon, by: CcByIcon, nc: CcNcIcon, sa: CcSaIcon }

/**
 * The Creative Commons licenses OCW Studio offers, with their icons. Its other
 * two choices, public domain and All Rights Reserved, get no card.
 */
const LICENSES: Record<
  string,
  { name: string; icons: (keyof typeof ICONS)[] }
> = {
  "https://creativecommons.org/licenses/by-nc-sa/4.0/": {
    name: "Attribution-NonCommercial-ShareAlike 4.0 International",
    icons: ["cc", "by", "nc", "sa"],
  },
  "https://creativecommons.org/licenses/by-nc/4.0/": {
    name: "Attribution-NonCommercial 4.0 International",
    icons: ["cc", "by", "nc"],
  },
  "https://creativecommons.org/licenses/by-sa/4.0/": {
    name: "Attribution-ShareAlike 4.0 International",
    icons: ["cc", "by", "sa"],
  },
  "https://creativecommons.org/licenses/by/4.0/": {
    name: "Attribution 4.0 International",
    icons: ["cc", "by"],
  },
}

const SUBJECTS = {
  video: "This video is",
  course: "The content of this course is",
}

type OcwLicenseProps = {
  license?: string | null
  /**
   * What the license covers: a video page shows the video's own license, a
   * series page the most restrictive license among the course's videos
   */
  scope: keyof typeof SUBJECTS
}

/**
 * The Creative Commons license of an OCW video or playlist. Renders nothing
 * without a license, or for one that is not in LICENSES.
 */
const OcwLicense: React.FC<OcwLicenseProps> = ({ license, scope }) => {
  const details = license ? LICENSES[license] : undefined
  if (!license || !details) return null
  return (
    <Card>
      <Text>
        {SUBJECTS[scope]} licensed under the Creative Commons{" "}
        <a href={license} {...externalLinkProps(license)}>
          {details.name}
        </a>
        .
      </Text>
      <Icons>
        {details.icons.map((icon) => (
          <Image key={icon} src={ICONS[icon]} alt="" />
        ))}
      </Icons>
    </Card>
  )
}

export default OcwLicense
