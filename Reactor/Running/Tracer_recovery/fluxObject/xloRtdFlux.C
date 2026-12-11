#include "fvMeshFunctionObject.H"
#include "addToRunTimeSelectionTable.H"
#include "volFields.H"
#include "surfaceFields.H"
#include "Time.H"
#include "PstreamReduceOps.H"
#include <cstdlib>
#include <fstream>
#include <iomanip>

namespace Foam
{
namespace functionObjects
{

class xloRtdFlux : public fvMeshFunctionObject
{
    std::ofstream output_;
    std::ofstream balance_;
    scalar maxFlux_;
    scalar maxConcentration_;
    scalar lastActive_;
    scalar lastTime_;
    bool stopped_;

    // Advective rates into and out of a physical patch are integrated
    // separately per face. The diffusion estimate uses the explicit D
    // from the benchmark's scalar1 transport object.
    void patchBudget
    (
        const word& name,
        const surfaceScalarField& phi,
        const volScalarField& tracer,
        scalar& intoDomain,
        scalar& outOfDomain,
        scalar& nominalDiffusionOut
    ) const
    {
        const label patch = mesh_.boundaryMesh().findPatchID(name);
        if (patch < 0)
        {
            FatalErrorInFunction << "Missing physical patch " << name << exit(FatalError);
        }
        const auto& flux = phi.boundaryField()[patch];
        const auto& concentration = tracer.boundaryField()[patch];
        const auto& area = mesh_.magSf().boundaryField()[patch];
        const tmp<scalarField> gradient = concentration.snGrad();
        forAll(flux, face)
        {
            if (flux[face] < 0)
            {
                intoDomain -= flux[face] * concentration[face];
            }
            else
            {
                outOfDomain += flux[face] * concentration[face];
            }
            nominalDiffusionOut -= 1e-10 * gradient()[face] * area[face];
        }
        reduce(intoDomain, sumOp<scalar>());
        reduce(outOfDomain, sumOp<scalar>());
        reduce(nominalDiffusionOut, sumOp<scalar>());
    }

public:
    TypeName("xloRtdFlux");

    xloRtdFlux(const word& name, const Time& runTime, const dictionary& dict)
    :
        fvMeshFunctionObject(name, runTime, dict),
        maxFlux_(0),
        maxConcentration_(0),
        lastActive_(0),
        lastTime_(-1),
        stopped_(false)
    {}

    bool read(const dictionary& dict)
    {
        return fvMeshFunctionObject::read(dict);
    }

    bool write() { return true; }

    bool execute()
    {
        const Time& runTime = mesh_.time();
        const scalar t = runTime.value();
        if (t <= 0 || t <= lastTime_)
        {
            return true;
        }
        if (!mesh_.foundObject<surfaceScalarField>("phi") ||
            !mesh_.foundObject<volScalarField>("s"))
        {
            FatalErrorInFunction << "Required fields phi and s are missing."
                << exit(FatalError);
        }

        const surfaceScalarField& phi = mesh_.lookupObject<surfaceScalarField>("phi");
        const volScalarField& tracer = mesh_.lookupObject<volScalarField>("s");
        if (phi.dimensions() != dimVolume/dimTime || tracer.dimensions() != dimless)
        {
            FatalErrorInFunction << "Expected volumetric phi and dimensionless s."
                << exit(FatalError);
        }

        const label outlet = mesh_.boundaryMesh().findPatchID("outlet");
        if (outlet < 0)
        {
            FatalErrorInFunction << "Missing outlet patch." << exit(FatalError);
        }
        const auto& flow = phi.boundaryField()[outlet];
        const auto& s = tracer.boundaryField()[outlet];
        const auto& area = mesh_.magSf().boundaryField()[outlet];
        scalar qOut = 0, qBack = 0, tracerOut = 0, sArea = 0, totalArea = 0;
        forAll(flow, face)
        {
            if (flow[face] > 0)
            {
                qOut += flow[face];
                tracerOut += flow[face] * s[face];
            }
            else
            {
                qBack -= flow[face];
            }
            sArea += s[face] * area[face];
            totalArea += area[face];
        }
        reduce(qOut, sumOp<scalar>());
        reduce(qBack, sumOp<scalar>());
        reduce(tracerOut, sumOp<scalar>());
        reduce(sArea, sumOp<scalar>());
        reduce(totalArea, sumOp<scalar>());
        const scalar c = sArea / totalArea;
        scalar inletIn = 0, inletOut = 0, inletDiff = 0;
        scalar outletIn = 0, outletOut = 0, outletDiff = 0;
        scalar wallIn = 0, wallOut = 0, wallDiff = 0;
        patchBudget("inlet", phi, tracer, inletIn, inletOut, inletDiff);
        patchBudget("outlet", phi, tracer, outletIn, outletOut, outletDiff);
        patchBudget("wall", phi, tracer, wallIn, wallOut, wallDiff);
        scalar inventory = 0;
        forAll(mesh_.V(), cell)
        {
            inventory += tracer[cell] * mesh_.V()[cell];
        }
        reduce(inventory, sumOp<scalar>());
        lastTime_ = t;

        if (Pstream::master())
        {
            if (!output_.is_open())
            {
                const char* path = std::getenv("RTD_FLUX_CSV");
                if (!path)
                {
                    FatalErrorInFunction << "RTD_FLUX_CSV is missing." << exit(FatalError);
                }
                output_.open(path, std::ios::out);
                output_ << "time_s,outlet_area_mean_s,q_out_m3_s,q_into_domain_m3_s,"
                    "outward_s_times_phi_m3_s,equivalent_outward_tracer_kg_s\n";
                output_ << std::setprecision(17);
            }
            if (!balance_.is_open())
            {
                const char* path = std::getenv("RTD_BALANCE_CSV");
                if (!path)
                {
                    FatalErrorInFunction << "RTD_BALANCE_CSV is missing." << exit(FatalError);
                }
                balance_.open(path, std::ios::out);
                balance_ << "time_s,delta_t_s,inlet_in_kg_s,inlet_out_kg_s,"
                    "outlet_in_kg_s,outlet_out_kg_s,wall_in_kg_s,wall_out_kg_s,"
                    "inlet_nominal_diffusion_out_kg_s,outlet_nominal_diffusion_out_kg_s,"
                    "wall_nominal_diffusion_out_kg_s,inventory_kg\n";
                balance_ << std::setprecision(17);
            }
            output_ << t << ',' << c << ',' << qOut << ',' << qBack << ',' << tracerOut
                    << ',' << 990 * tracerOut << std::endl;
            balance_ << t << ',' << runTime.deltaTValue() << ',' << 990 * inletIn
                     << ',' << 990 * inletOut << ',' << 990 * outletIn << ',' << 990 * outletOut
                     << ',' << 990 * wallIn << ',' << 990 * wallOut << ',' << 990 * inletDiff
                     << ',' << 990 * outletDiff << ',' << 990 * wallDiff
                     << ',' << 990 * inventory << std::endl;
            if (!output_ || !balance_)
            {
                FatalErrorInFunction << "Could not write tracer flux or balance CSV." << exit(FatalError);
            }
        }
        // Require ten seconds of low concentration and low outward tracer flux.
        maxFlux_ = max(maxFlux_, tracerOut);
        maxConcentration_ = max(maxConcentration_, c);
        if (mag(tracerOut) > 0.001 * maxFlux_ || mag(c) > 0.001 * maxConcentration_)
        {
            lastActive_ = t;
        }
        if (!stopped_ && t >= 60 && t - lastActive_ >= 10 &&
            maxFlux_ > 1e-12 && maxConcentration_ > 1e-8)
        {
            stopped_ = true;
            Info << "RTD_TAIL_RESOLVED at t=" << t << " s" << endl;
            const_cast<Time&>(runTime).setEndTime(t);
        }
        return true;
    }
};

defineTypeNameAndDebug(xloRtdFlux, 0);
addToRunTimeSelectionTable(functionObject, xloRtdFlux, dictionary);

}
}
