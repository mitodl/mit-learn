import { styled } from "ol-components"

/** A section's heading, under a short red rule. */
const SectionTitle = styled.h2(({ theme }) => ({
  ...theme.typography.h2,
  color: theme.custom.colors.black,
  margin: 0,
  "&::before": {
    content: '""',
    display: "block",
    width: "52px",
    height: "2px",
    marginBottom: "12px",
    backgroundColor: theme.custom.colors.red,
  },
  [theme.breakpoints.down("sm")]: {
    ...theme.typography.h4,
  },
}))

export default SectionTitle
