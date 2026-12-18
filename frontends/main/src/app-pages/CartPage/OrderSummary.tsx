import React, { useId, useState } from "react"
import { useQueryClient } from "@tanstack/react-query"
import type { AxiosError } from "axios"
import { styled } from "ol-components"
import {
  Button,
  FormFieldWrapper,
  Input,
  VisuallyHidden,
} from "@mitodl/smoot-design"
import type {
  BasketWithProduct,
  DiscountResultEnum,
  V0Discount,
} from "@mitodl/mitxonline-api-axios/v0"
import { basketQueries } from "api/mitxonline-hooks/baskets"
import type { useAddDiscount } from "api/mitxonline-hooks/baskets"
import { formatMoney } from "@/app-pages/ReceiptPage/receiptUtils"
import { discountKind } from "@/app-pages/ProductPages/appliedSavings"
import {
  INFO_BODY,
  INFO_LABEL,
  InfoPopoverButton,
} from "@/app-pages/ProductPages/AppliedSavingsCard"
import { CartCard, CartCardHeading } from "./CartCard"

const Rows = styled.dl({
  display: "flex",
  flexDirection: "column",
  gap: "16px",
  margin: 0,
})

const Row = styled.div(({ theme }) => ({
  ...theme.typography.body2,
  color: theme.custom.colors.darkGray2,
  display: "flex",
  justifyContent: "space-between",
  gap: "16px",
  dt: { fontWeight: theme.typography.fontWeightBold },
  dd: { margin: 0, whiteSpace: "nowrap" },
}))

const DiscountRow = styled(Row)(({ theme }) => ({
  dd: { color: theme.custom.colors.green },
}))

/**
 * The discount's term, with what the discount is on a second line. Both lines
 * live in the `dt` so a screen reader reads them as one term paired with one
 * amount.
 */
const SavingsTerm = styled.dt({
  display: "flex",
  flexDirection: "column",
  gap: "4px",
})

const SavingsSource = styled.span(({ theme }) => ({
  ...theme.typography.body3,
  fontWeight: theme.typography.fontWeightRegular,
}))

/**
 * What the basket's discount is, as product pages name it, with a popover for
 * the two kinds with a rule behind them. Aid is named; a credit's source would
 * name the purchase it spends, but the basket's discount doesn't carry one.
 * Any other discount MITx Online didn't attach automatically is named by its
 * code. That is usually one the learner entered, but contract pricing is also
 * attached unmarked, so its generated code shows too.
 */
const savingsDetail = (
  discount: V0Discount | undefined,
): { source: string | null; info: string | null } => {
  if (!discount) return { source: null, info: null }
  const kind = discountKind(discount)
  const source =
    kind === "aid"
      ? "Financial aid"
      : kind === "other" && !discount.automatic
        ? `Code: ${discount.discount_code}`
        : null
  return { source, info: INFO_BODY[kind] }
}

const TotalRow = styled(Row)(({ theme }) => ({
  ...theme.typography.h5,
  borderTop: `1px solid ${theme.custom.colors.lightGray2}`,
  paddingTop: "24px",
  dt: { fontWeight: "inherit" },
  [theme.breakpoints.down("sm")]: theme.typography.subtitle1,
}))

// The button shares a row with the input rather than the whole field, so it
// lines up with the input whether or not the label and error text are shown.
const CodeInputRow = styled.div({
  display: "flex",
  alignItems: "center",
  gap: "8px",
  width: "100%",
  // The input takes the space the button leaves.
  "& > :first-child": { flex: 1, minWidth: 0 },
})

const CodeStatus = styled.p(({ theme }) => ({
  ...theme.typography.body3,
  color: theme.custom.colors.darkGray2,
  margin: 0,
}))

type CodeOutcome = DiscountResultEnum | "invalid" | "failed"

/** Copy for an outcome that leaves the field valid. */
const STATUS_COPY: Partial<Record<CodeOutcome, string>> = {
  applied: "Discount code applied.",
  not_better:
    "This code doesn't lower your price, so your current discount stays.",
  contract_code_kept:
    "Your organization's pricing applies to this item, so this code can't be added to it.",
  failed: "We couldn't check this code. Please try again.",
}

/**
 * MITx Online answers a code that doesn't exist and one that isn't valid for
 * the basket with the same 404, so the learner sees one message for both. It
 * shows under the field and is also announced from the status region, since a
 * screen reader doesn't read out a field's changed description.
 */
const INVALID_COPY = "This code isn't valid for this item."

type DiscountCodeProps = {
  /** Held by the page, so checkout can wait for a code in flight. */
  addDiscount: ReturnType<typeof useAddDiscount>
  /** E.g. while checkout is in flight. */
  disabled: boolean
}

const DiscountCodeForm: React.FC<DiscountCodeProps> = ({
  addDiscount,
  disabled,
}) => {
  const queryClient = useQueryClient()
  const [code, setCode] = useState("")
  const [outcome, setOutcome] = useState<CodeOutcome | null>(null)
  const trimmed = code.trim()

  const handleSubmit = (event: React.FormEvent) => {
    event.preventDefault()
    if (!trimmed || addDiscount.isPending || disabled) return
    setOutcome(null)
    addDiscount.mutate(trimmed, {
      onSuccess: (response) => {
        setOutcome(response.discount_result)
        if (response.discount_result === "applied") setCode("")
      },
      onError: (error) => {
        const status = (error as AxiosError).response?.status
        setOutcome(status === 404 ? "invalid" : "failed")
        // A basket emptied elsewhere (e.g. another tab) also answers 404, so
        // refetch it: the page then shows the empty cart instead.
        if (status === 404) {
          queryClient.invalidateQueries({
            queryKey: basketQueries.current().queryKey,
          })
        }
      },
    })
  }

  const status = outcome ? STATUS_COPY[outcome] : undefined
  return (
    <>
      <form onSubmit={handleSubmit} noValidate>
        <FormFieldWrapper
          label="Discount code"
          fullWidth
          error={outcome === "invalid"}
          errorText={outcome === "invalid" ? INVALID_COPY : undefined}
        >
          {({ labelId: _labelId, ...inputProps }) => (
            <CodeInputRow>
              <Input
                {...inputProps}
                name="discount_code"
                size="small"
                value={code}
                onChange={(event) => setCode(event.target.value)}
              />
              <Button
                type="submit"
                variant="secondary"
                size="small"
                disabled={!trimmed || addDiscount.isPending || disabled}
              >
                Apply
              </Button>
            </CodeInputRow>
          )}
        </FormFieldWrapper>
      </form>
      <CodeStatus role="status">
        {outcome === "invalid" ? (
          <VisuallyHidden>{INVALID_COPY}</VisuallyHidden>
        ) : (
          status
        )}
      </CodeStatus>
    </>
  )
}

/**
 * The basket's price, discount, taxes and total, with the discount code field.
 * The total is `grand_total`, the amount the payment page charges.
 */
const OrderSummary: React.FC<
  { basket: BasketWithProduct } & DiscountCodeProps
> = ({ basket, addDiscount, disabled }) => {
  const headingId = useId()
  const discount = Number(basket.total_price) - Number(basket.discounted_price)
  const savings = savingsDetail(basket.discounts[0]?.redeemed_discount)
  return (
    <CartCard aria-labelledby={headingId}>
      <CartCardHeading id={headingId}>Order summary</CartCardHeading>
      <Rows>
        <Row>
          <dt>Price</dt>
          <dd>{formatMoney(basket.total_price)}</dd>
        </Row>
        {discount > 0 ? (
          <DiscountRow>
            <SavingsTerm>
              <span>
                {INFO_LABEL}
                {savings.info ? (
                  <InfoPopoverButton body={savings.info} />
                ) : null}
              </span>
              {savings.source ? (
                <SavingsSource>{savings.source}</SavingsSource>
              ) : null}
            </SavingsTerm>
            <dd>
              {/* U+2212 with a hidden word, as product pages write it: screen
                  readers don't announce either sign reliably. */}
              <VisuallyHidden>minus </VisuallyHidden>
              <span aria-hidden="true">&minus; </span>
              {formatMoney(discount)}
            </dd>
          </DiscountRow>
        ) : null}
        {basket.taxes
          .filter((tax) => Number(tax.tax_amount) > 0)
          .map((tax) => (
            <Row key={`${tax.tax_rate_name}-${tax.rate}`}>
              <dt>
                {tax.tax_rate_name} ({Number(tax.rate)}%)
              </dt>
              <dd>{formatMoney(tax.tax_amount)}</dd>
            </Row>
          ))}
        <TotalRow>
          <dt>Total</dt>
          <dd>{formatMoney(basket.grand_total)}</dd>
        </TotalRow>
      </Rows>
      <DiscountCodeForm addDiscount={addDiscount} disabled={disabled} />
    </CartCard>
  )
}

export default OrderSummary
