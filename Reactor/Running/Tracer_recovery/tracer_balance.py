"""Integrate the measured directional boundary tracer rates and check closure."""
import json

import numpy as np


RATE_COLUMNS = (
    "inlet_in", "inlet_out", "outlet_in", "outlet_out", "wall_in", "wall_out",
    "inlet_nominal_diffusion_out", "outlet_nominal_diffusion_out", "wall_nominal_diffusion_out",
)


def check_balance(folder, outlet_time, advective_outlet_mass_rate):
    raw = np.loadtxt(str(folder / "tracer_balance_raw.csv"), delimiter=",", skiprows=1)
    if raw.shape != (len(outlet_time), 12) or not np.isfinite(raw).all():
        raise ValueError("Tracer balance record is incomplete or has nonfinite values.")
    time = raw[:, 0]
    np.testing.assert_array_equal(time, outlet_time)
    np.testing.assert_allclose(raw[:, 5], advective_outlet_mass_rate, rtol=1e-12, atol=1e-28)

    dt = np.diff(np.r_[0.0, time])
    rates = raw[:, 2:11]
    # The CFD case uses Euler. Use current step rates for the primary estimate,
    # then report trapezoidal reconstruction as a sampling-sensitivity check.
    accumulated = np.cumsum(dt[:, None] * rates, axis=0)
    previous_rates = np.vstack([rates[0], rates[:-1]])
    trapped = np.cumsum(dt[:, None] * (rates + previous_rates) / 2, axis=0)
    # The verified inlet design starts with internalField uniform 0.
    inventory = raw[:, -1]
    total_in = accumulated[:, 0] + accumulated[:, 2] + accumulated[:, 4]
    total_out = accumulated[:, 1] + accumulated[:, 3] + accumulated[:, 5]
    diffusion_out = accumulated[:, 6:].sum(axis=1)
    advective_residual = total_in - total_out - inventory
    residual = advective_residual - diffusion_out

    def terminal(values):
        sums = values[-1]
        total = dict(zip(RATE_COLUMNS, sums.tolist()))
        advective_in = sums[0] + sums[2] + sums[4]
        advective_out = sums[1] + sums[3] + sums[5]
        diffusive_out = sums[6:].sum()
        if sums[0] <= 0:
            raise ValueError("No measurable inlet tracer injection.")
        remainder = advective_in - advective_out - inventory[-1]
        total.update(
            initial_inventory=0.0,
            final_inventory=float(inventory[-1]),
            advective_residual=float(remainder),
            nominal_diffusion_out_net=float(diffusive_out),
            residual_with_nominal_diffusion=float(remainder-diffusive_out),
            residual_percent_of_inlet_in=float(100*(remainder-diffusive_out)/sums[0]),
        )
        return total

    np.savetxt(
        str(folder / "tracer_balance_timeseries.csv"),
        np.column_stack([time, accumulated, inventory, advective_residual, residual]),
        delimiter=",", comments="", fmt="%.17g",
        header=",".join(["time_s", *("cumulative_" + key + "_kg" for key in RATE_COLUMNS),
                         "inventory_kg", "advective_residual_kg", "residual_with_nominal_diffusion_kg"]),
    )
    report = {
        "units": "Equivalent kg per unit inlet tracer mass fraction. The passive scalar s is dimensionless and rho=990 kg/m^3 is assumed.",
        "last_sample_s": float(time[-1]),
        "sample_count": len(time),
        "primary_quadrature": "Right endpoint on the actual time grid, including the first CFD time step.",
        "secondary_quadrature": "Trapezoids on the actual time grid, using first sampled flux as the initial limit.",
        "max_delta_t_log_vs_grid_difference_s": float(np.max(np.abs(raw[:,1] - dt))),
        "advective_rates": "Integrate rho*s*abs(phi) separately for incoming and outgoing faces.",
        "nominal_diffusion": "Signed outward estimate -rho*1e-10*snGrad(s)*area. This does not reconstruct all discrete scalar transport fluxes.",
        "closure": "The residual is the unassigned balance. It is not attributed to any boundary or forced to zero.",
        "right_endpoint_kg": terminal(accumulated),
        "trapezoidal_kg": terminal(trapped),
    }
    (folder / "tracer_mass_balance.json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")
    return report
