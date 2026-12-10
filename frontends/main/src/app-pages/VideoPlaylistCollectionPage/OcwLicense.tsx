import React from "react"
import Image from "next/image"
import { styled } from "ol-components"
import type { LearningResourceOfferor } from "api/v1"
import { CC_BY_NC_SA_URL } from "@/app-pages/TermsPage/TermsPage"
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
  padding: "24px",
  backgroundColor: theme.custom.colors.white,
  border: `1px solid ${theme.custom.colors.lightGray2}`,
  borderRadius: "8px",
  [theme.breakpoints.down("sm")]: {
    flexDirection: "column",
    alignItems: "flex-start",
    marginTop: "32px",
    padding: "16px",
  },
}))

const Text = styled.p(({ theme }) => ({
  ...theme.typography.body2,
  color: theme.custom.colors.darkGray2,
  margin: 0,
  a: {
    color: "inherit",
    textDecoration: "underline",
  },
}))

const Icons = styled.div({
  display: "flex",
  gap: "12px",
  flexShrink: 0,
})

type OcwLicenseProps = {
  resource?: { offered_by?: LearningResourceOfferor | null }
}

/**
 * The Creative Commons license OCW publishes its content under, shown on a
 * video or playlist from OCW. Renders nothing for other offerors.
 */
const OcwLicense: React.FC<OcwLicenseProps> = ({ resource }) => {
  if (resource?.offered_by?.code !== "ocw") return null
  return (
    <Card>
      <Text>
        The content of this course is licensed under the Creative Commons{" "}
        <a href={CC_BY_NC_SA_URL} {...externalLinkProps(CC_BY_NC_SA_URL)}>
          Attribution-NonCommercial-ShareAlike 4.0 International
        </a>
        .
      </Text>
      <Icons>
        <Image src={CcIcon} alt="" />
        <Image src={CcByIcon} alt="" />
        <Image src={CcNcIcon} alt="" />
        <Image src={CcSaIcon} alt="" />
      </Icons>
    </Card>
  )
}

export default OcwLicense
