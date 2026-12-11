import React from "react"
import { render, screen } from "@testing-library/react"
import { BaseLearningResourceCard } from "./BaseLearningResourceCard"
import { ThemeProvider } from "../ThemeProvider/ThemeProvider"

const renderCard = (
  props: React.ComponentProps<typeof BaseLearningResourceCard>,
) => {
  return render(
    <ThemeProvider>
      <BaseLearningResourceCard {...props} />
    </ThemeProvider>,
  )
}

describe("BaseLearningResourceCard", () => {
  it("renders loading skeleton when isLoading is true", () => {
    renderCard({ isLoading: true })

    const skeletons = screen.getAllByRole("generic").filter((el) => {
      return el.tagName === "SPAN" && el.className.includes("MuiSkeleton")
    })
    expect(skeletons.length).toBeGreaterThan(0)
  })

  it("renders with all display data", () => {
    renderCard({
      title: "Introduction to Programming",
      resourceType: "Course",
      resourcePrice: "$100",
      hasCertificate: true,
      certificatePrice: "$50",
      startLabel: "Starts: ",
      startDate: "Jan 15, 2026",
      href: "/courses/intro-programming",
      ariaLabel: "Course: Introduction to Programming",
    })

    expect(screen.getByText("Introduction to Programming")).toBeInTheDocument()
    expect(screen.getByText("Course")).toBeInTheDocument()
    expect(screen.getByText("$100")).toBeInTheDocument()
    expect(screen.getByText("Starts:")).toBeInTheDocument()
    expect(screen.getByText("Jan 15, 2026")).toBeInTheDocument()
  })

  it("renders without optional fields", () => {
    renderCard({
      title: "Basic Course",
      href: "/courses/basic",
    })

    expect(screen.getByText("Basic Course")).toBeInTheDocument()
  })

  it("renders action buttons when provided", () => {
    const handleClick = jest.fn()
    renderCard({
      title: "Course with Actions",
      actions: [
        {
          onClick: handleClick,
          "aria-label": "Add to list",
          icon: <span>+</span>,
          filled: false,
        },
      ],
    })

    const button = screen.getByRole("button", { name: "Add to list" })
    expect(button).toBeInTheDocument()
  })

  it("displays certificate with type name", () => {
    renderCard({
      title: "Certified Course",
      hasCertificate: true,
      certificatePrice: "$50",
      certificateTypeName: "MicroMasters Credential",
    })

    expect(screen.getByText("MicroMasters Credential:")).toBeInTheDocument()
  })

  it("displays certificate price", () => {
    renderCard({
      title: "Priced Course",
      hasCertificate: true,
      certificatePrice: "$99",
      resourcePrice: "$99",
    })

    const prices = screen.getAllByText("$99")
    expect(prices.length).toBeGreaterThan(0)
  })

  it("displays generic certificate label when no type name provided", () => {
    renderCard({
      title: "Generic Cert Course",
      hasCertificate: true,
      certificatePrice: "$50",
    })

    // Appears twice due to responsive display (mobile + desktop variants)
    const certificates = screen.getAllByText("Certificate:")
    expect(certificates.length).toBeGreaterThan(0)
  })

  it("renders footerContent when provided", () => {
    renderCard({
      title: "Course with Footer",
      footerContent: <div data-testid="custom-footer">Custom Footer</div>,
    })

    expect(screen.getByTestId("custom-footer")).toBeInTheDocument()
    expect(screen.getByText("Custom Footer")).toBeInTheDocument()
  })

  it("does not display certificate when hasCertificate is false", () => {
    renderCard({
      title: "No Certificate Course",
      hasCertificate: false,
      resourcePrice: "$100",
    })

    expect(screen.queryByText("Certificate")).not.toBeInTheDocument()
  })
})
