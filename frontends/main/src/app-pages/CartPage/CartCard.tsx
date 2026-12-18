import { styled } from "ol-components"
import { ReceiptCard } from "@/page-components/ReceiptCard/ReceiptCard"

/** The receipt's card, as a section so each part of the cart is a region. */
const CartCard = ReceiptCard.withComponent("section")

const CartCardHeading = styled.h2(({ theme }) => ({
  ...theme.typography.h5,
  color: theme.custom.colors.darkGray2,
  margin: 0,
  [theme.breakpoints.down("sm")]: theme.typography.subtitle1,
}))

export { CartCard, CartCardHeading }
