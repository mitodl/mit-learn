import { styled } from "ol-components"

/**
 * The redesign's page titles and the lead beside them, shared by the home
 * page's hero and the Explore page's banner. Each banner lays them out itself.
 */

/** The page title: 88px, 72px below `lg`, 40px on phones. */
export const HeroTitle = styled.h1(({ theme }) => ({
  fontFamily: theme.typography.fontFamily,
  fontWeight: theme.typography.fontWeightBold,
  fontSize: theme.typography.pxToRem(88),
  lineHeight: theme.typography.pxToRem(84),
  letterSpacing: "-2.64px",
  color: theme.custom.colors.black,
  margin: 0,
  [theme.breakpoints.down("lg")]: {
    fontSize: theme.typography.pxToRem(72),
    lineHeight: theme.typography.pxToRem(70),
    letterSpacing: "-2px",
  },
  [theme.breakpoints.down("sm")]: {
    fontSize: theme.typography.pxToRem(40),
    lineHeight: theme.typography.pxToRem(40),
    letterSpacing: "normal",
  },
}))

/** The sentence above the search box. */
export const HeroLead = styled.p(({ theme }) => ({
  ...theme.typography.body1,
  fontSize: theme.typography.pxToRem(18),
  lineHeight: theme.typography.pxToRem(26),
  color: theme.custom.colors.darkGray2,
  margin: 0,
}))
