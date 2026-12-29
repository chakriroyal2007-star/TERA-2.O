import { describe, it, expect, vi, afterEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ReportPage, Landing, TrackPage } from "./Public";
import { WomensSafety } from "./WomensSafety";
import { Login } from "./Auth";
vi.mock("./Map", () => ({ Map: () => null }));
function mount(node: React.ReactNode) {
  return render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { retry: false } } })
      }
    >
      <MemoryRouter>{node}</MemoryRouter>
    </QueryClientProvider>,
  );
}
afterEach(() => vi.unstubAllGlobals());

function mockIntake(request: typeof fetch, state = "open") {
  vi.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) =>
    String(input).endsWith("/public/intake-status")
      ? Promise.resolve(new Response(JSON.stringify({ state })))
      : request(input, init),
  );
}

describe("Public workflows", () => {
  it("requests and submits GPS only after SOS confirmation", async () => {
    const request = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ case_id: "TERA-123", tracking_code: "TRK-123" }),
    });
    const getCurrentPosition = vi.fn((resolve) => resolve({
      coords: { latitude: 12.3, longitude: 76.4, accuracy: 15 },
    }));
    mockIntake(request);
    vi.stubGlobal("navigator", { geolocation: { getCurrentPosition } });
    mount(<WomensSafety />);
    const start = screen.getByRole("button", { name: "Start SOS" });
    await waitFor(() => expect(start).toBeEnabled());
    fireEvent.click(start);
    expect(getCurrentPosition).not.toHaveBeenCalled();
    expect(request).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Yes, send my SOS" }));
    await screen.findByText(/TERA received your SOS/);
    expect(getCurrentPosition).toHaveBeenCalledOnce();
    expect(JSON.parse(request.mock.calls[0][1].body)).toMatchObject({
      latitude: 12.3, longitude: 76.4, reporting_for: "self",
    });
    expect(screen.getByText(/Police dispatch is unconfirmed/)).toBeInTheDocument();
  });

  it("falls back to a landmark and retries an unconfirmed SOS with the same payload", async () => {
    const request = vi.fn()
      .mockRejectedValueOnce(new Error("Network unavailable"))
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ case_id: "TERA-123", tracking_code: "TRK-123" }),
      });
    mockIntake(request);
    vi.stubGlobal("navigator", {
      geolocation: { getCurrentPosition: (_resolve: unknown, reject: () => void) => reject() },
    });
    mount(<WomensSafety />);
    const start = screen.getByRole("button", { name: "Start SOS" });
    await waitFor(() => expect(start).toBeEnabled());
    fireEvent.click(start);
    fireEvent.click(screen.getByRole("button", { name: "Yes, send my SOS" }));
    const landmark = await screen.findByLabelText("Location or nearby landmark");
    expect(request).not.toHaveBeenCalled();
    fireEvent.change(landmark, { target: { value: "Main market entrance" } });
    fireEvent.click(screen.getByRole("button", { name: "Send SOS with landmark" }));
    fireEvent.click(await screen.findByRole("button", { name: "Retry SOS" }));
    await screen.findByText(/TERA received your SOS/);
    expect(request).toHaveBeenCalledTimes(2);
    expect(request.mock.calls[0][1].body).toBe(request.mock.calls[1][1].body);
    expect(JSON.parse(request.mock.calls[0][1].body)).toMatchObject({ address: "Main market entrance" });
  });

  it("offers reporting without requiring sign in", () => {
    mount(<Landing />);
    expect(
      screen.getByRole("link", { name: /Report an emergency/ }),
    ).toHaveAttribute("href", "/report");
  });
  it("validates emergency detail before contacting backend", async () => {
    const request = vi.fn();
    mockIntake(request);
    mount(<ReportPage />);
    const submit = screen.getByRole("button", { name: /Submit emergency report/ });
    await waitFor(() => expect(submit).toBeEnabled());
    fireEvent.click(submit);
    await waitFor(() => expect(screen.getAllByRole("alert")).toHaveLength(2));
    expect(request).not.toHaveBeenCalledWith(
      expect.stringContaining("/incidents"),
      expect.anything(),
    );
  });
  it("does not claim that unconfigured Google authentication works", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue({
          ok: true,
          json: async () => ({ google: false, email: true }),
        }),
    );
    mount(<Login />);
    await screen.findByText(
      "Google sign-in is currently unavailable. Sign in with your email below.",
    );
    expect(
      screen.queryByRole("link", { name: "Continue with Google" }),
    ).not.toBeInTheDocument();
    expect(screen.getByLabelText("Email address")).toBeInTheDocument();
  });
  it("offers Google sign-in when the backend reports it configured", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ google: true, email: true }),
    }));
    mount(<Login />);
    expect(await screen.findByRole("link", { name: "Continue with Google" }))
      .toHaveAttribute("href", "/api/v1/auth/google");
  });
  it("shows server errors instead of a success screen", async () => {
    mockIntake(
      vi
        .fn()
        .mockResolvedValue({
          ok: false,
          status: 503,
          json: async () => ({ detail: "Reporting service unavailable" }),
        }),
    );
    mount(<ReportPage />);
    const submit = screen.getByRole("button", { name: /Submit emergency report/ });
    await waitFor(() => expect(submit).toBeEnabled());
    fireEvent.change(screen.getByLabelText("What is happening?"), {
      target: { value: "A clear emergency description" },
    });
    fireEvent.change(screen.getByLabelText("Address or nearby landmark"), {
      target: { value: "A known location" },
    });
    fireEvent.click(submit);
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Reporting service unavailable",
    );
  });
  it("submits through the original form when the server can save reports without dispatch", async () => {
    const request = vi.fn().mockImplementation(async (input) => {
      if (String(input).endsWith("/incidents")) {
        return new Response(JSON.stringify({
          id: "case-id",
          case_id: "TERA-123",
          tracking_code: "TRK-123",
          status: "reported",
          pdf_url: "/report.pdf",
          intake_coverage: "outside",
        }), { status: 201 });
      }
      return new Response(JSON.stringify([]));
    });
    mockIntake(request, "report_only");
    mount(<ReportPage />);
    expect(await screen.findByText(/Emergency dispatch is unavailable/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("What is happening?"), { target: { value: "A sample incident description" } });
    fireEvent.change(screen.getByLabelText("Address or nearby landmark"), { target: { value: "Training Road junction" } });
    fireEvent.click(screen.getByRole("button", { name: /Submit emergency report/ }));
    expect(await screen.findByText(/Emergency Report Submitted Successfully/)).toBeInTheDocument();
    expect(screen.getByText(/No staffed pilot coverage/)).toBeInTheDocument();
  });
  it("displays ETA and response route on public tracking page", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({
          status: "en_route",
          created_at: "2026-11-15T12:00:00Z",
          timeline: [{ kind: "incident.verified", at: "2026-11-15T12:01:00Z" }],
          eta_label: "12 min from recent GPS",
          eta_source: "live_road",
          eta_seconds: 720,
          distance_meters: 5400,
          route_polyline: [
            [17.385, 78.486],
            [17.44, 78.348],
          ],
        }),
      }),
    );
    render(
      <QueryClientProvider
        client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
      >
        <MemoryRouter initialEntries={["/track/TRK-TEST1234"]}>
          <Routes>
            <Route path="/track/:code" element={<TrackPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(await screen.findByText("12 min from recent GPS")).toBeInTheDocument();
    expect(screen.getByText(/Road distance to incident: 5.4 km/)).toBeInTheDocument();
  });
});
