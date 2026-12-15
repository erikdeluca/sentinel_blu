"""Offline spatial/temporal forcing with explicit A-SHALLOW1 budget exclusion."""
from dataclasses import dataclass
from pathlib import Path
import json
import numpy as np
import pandas as pd
from functools import lru_cache
import xarray as xr
from .core import ROOT, SECTORS, read, sha256

DATES = pd.date_range('2026-08-01','2026-11-30',freq='D')
HOURS = pd.date_range('2026-08-01','2026-12-01',freq='h',inclusive='left')
SOLUBILITY_VERSION = 'Garcia-Gordon-1992/Table-1/ml-L/ITS90/standard-atmosphere/v1'
# Published mL/L coefficient set (not umol/kg coefficients). Primary copy not in cache.
GG_A = (2.00907,3.22014,4.05010,4.94457,-.256847,3.88767)
GG_B = (-.00624523,-.00737614,-.0103410,-.00817083)
GG_C = -4.88682e-7

class ForcingGateError(ValueError):
    """Raised when the mandatory spatial preflight rejects a sector."""
    def __init__(self,report: dict):
        self.report = report
        super().__init__('Forcing preflight failed: '+json.dumps(report.get('errors',report),sort_keys=True))
    def __reduce__(self):
        return (type(self),(self.report,))

def saturation(T, S) -> np.ndarray:
    """Garcia & Gordon 1992, mL O2/L, practical salinity, ITS-90 Celsius."""
    T,S = np.asarray(T),np.asarray(S)
    if np.any(~np.isfinite(T)) or np.any(~np.isfinite(S)) or np.any(T<=-273.15) or np.any(T>=298.15) or np.any(S<0):
        raise ValueError('invalid saturation inputs')
    ts = np.log((298.15-T)/(273.15+T))
    return np.exp(sum(a*ts**i for i,a in enumerate(GG_A))+
                  S*sum(b*ts**i for i,b in enumerate(GG_B))+GG_C*S*S)

def coordinate_index(values, target: float) -> int:
    """Position of the single coordinate matching ``target``; ambiguous matches are an error."""
    matches = np.flatnonzero(np.abs(np.asarray(values)-target)<=.0001)
    if len(matches)!=1:
        raise ValueError(f'coordinate {target}: {len(matches)} matches')
    return int(matches[0])

def wind_components(speed, direction) -> tuple[np.ndarray, np.ndarray]:
    """Eastward and northward wind components from speed and meteorological direction."""
    a = np.deg2rad(direction)
    return -np.asarray(speed)*np.sin(a),-np.asarray(speed)*np.cos(a)

def wind_direction(u, v) -> np.ndarray:
    """Meteorological direction (degrees) from components; calm cells give NaN."""
    speed = np.hypot(u,v)
    return np.where(speed<.1,np.nan,np.mod(np.rad2deg(np.arctan2(-u,-v)),360))

def bora_diagnostic(speed, direction) -> dict:
    """Report whether the October wind record triggers the (still unspecified) bora event."""
    speed,direction = np.asarray(speed),np.asarray(direction)
    daily = speed.reshape(-1,24).mean(axis=1)
    u,v = wind_components(speed,direction)
    angle = wind_direction(u.reshape(-1,24).mean(1),v.reshape(-1,24).mean(1))
    hits = np.flatnonzero((daily>=8)&np.isfinite(angle)&(angle>=0)&(angle<=90))
    return dict(status='deferred/no_trigger' if not len(hits) else 'deferred/specification_required',
                daily_scalar_max_m_s=float(daily.max()),candidate_days=hits.tolist())

def load_wind() -> tuple[pd.DataFrame, np.ndarray, dict]:
    """Event winds, the eleven-year hourly climatology and the bora diagnostic.

    Both series are validated for hourly completeness before use.
    """
    raw = read('data/raw/openmeteo/era5_hourly_central_gulf.json')
    if raw['meta']['hourly_units']['wind_speed_10m']!='m/s':
        raise ValueError('wind units must be m/s')
    time = pd.DatetimeIndex(raw['time'])
    if time.has_duplicates or not time.equals(pd.date_range(time[0],time[-1],freq='h')):
        raise ValueError('ERA5 UTC hourly gaps/duplicates')
    values = np.column_stack([raw['wind_speed_10m'],raw['wind_direction_10m']]).astype(float)
    if not np.isfinite(values).all():
        raise ValueError('missing wind values')
    f = pd.DataFrame(values,index=time,columns=['speed','direction'])
    event = f.reindex(HOURS)
    if not np.isfinite(event.to_numpy()).all():
        raise ValueError('incomplete 122-day ERA5 support')
    ref = f.loc['2015':'2025'].copy()
    u,v = wind_components(ref.speed,ref.direction)
    ref['u'],ref['v'] = u,v
    ref = ref[~((ref.index.month==2)&(ref.index.day==29))]
    counts = ref.groupby(ref.index.strftime('%m-%d-%H')).size()
    if len(counts)!=8760 or not (counts==11).all():
        raise ValueError('incomplete eleven-year ERA5 climatology')
    clim = ref.groupby(ref.index.strftime('%m-%d-%H'))[['u','v']].mean()
    cycle = pd.date_range('2025-08-01',periods=8760,freq='h')
    w = clim.loc[cycle.strftime('%m-%d-%H')]
    return event, np.hypot(w.u,w.v).to_numpy(), bora_diagnostic(
        f.loc['2026-10'].speed.to_numpy(),f.loc['2026-10'].direction.to_numpy())

@lru_cache(maxsize=1)
def geometry() -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, float, float]:
    """Static DTM label grid, longitudes, latitudes, depths, cell areas and cell spacings."""
    with np.load(ROOT/'data/spatial/sector_labels.npz') as z:
        label,lon,lat,H = (z[k].copy() for k in ('label','lon','lat','depth'))
    dx,dy = abs(np.diff(lon).mean()),abs(np.diff(lat).mean())
    area = np.broadcast_to((111320**2*dx*dy*np.cos(np.deg2rad(lat)))[:,None],H.shape)
    return label,lon,lat,H,area,dx,dy

def budget_geometry(h: np.ndarray, a: np.ndarray, shallow: np.ndarray) -> dict:
    """All layer volumes and sediment area exclude the same shallow cells."""
    total=float(a.sum()); ash=float(a[shallow].sum()); h=h[~shallow]; a=a[~shallow]
    if not len(h) or a.sum()<=0:raise ValueError('no budget cells remain')
    b=np.minimum(3,h/3);s=np.minimum(5,h/3)
    return dict(area_m2=float(a.sum()),sector_area_m2=total,shallow_area_m2=ash,a_sh=ash/total,
        bottom_volume_m3=float((a*b).sum()),h_eff_m=float((a*b).sum()/a.sum()),
        surface_volume_m3=float((a*s).sum()),intermediate_volume_m3=float((a*(h-b-s)).sum()),
        n_cells=len(h),shallow_cells=int(shallow.sum()))

@lru_cache(maxsize=7)
def shallow_mask(sector: str) -> np.ndarray:
    """DTM cells shallower than every contributing support profile (excluded from all budgets)."""
    label,lon,lat,H,area,dx,dy=geometry();local=label==int(sector[1:]);bad=np.zeros_like(local)
    represented=np.zeros_like(local)
    with xr.open_dataset(ROOT/'data/raw/copernicus/cmems_mod_med_phy_my_4.2km_static_gulf.nc') as ds:
        hx=abs(np.diff(ds.longitude.values.astype(float)).mean())/2
        hy=abs(np.diff(ds.latitude.values.astype(float)).mean())/2
        minima=[]
        for cell in support_cells(sector):
            i=coordinate_index(ds.longitude.values,cell['lon']);j=coordinate_index(ds.latitude.values,cell['lat'])
            wet=ds.depth.values[ds['mask'].values[:,j,i].astype(bool)]
            if not len(wet):raise ValueError('designated support cell has no wet levels')
            minima.append(float(wet.min()))
            overlap=local if sector=='S2' else local & (np.abs(lon[None,:]-cell['lon'])<hx+dx/2) & (np.abs(lat[:,None]-cell['lat'])<hy+dy/2)
            bad |= overlap & (H<minima[-1]);represented |= overlap
        # Borrowed mean requires levels wet in every contributing support profile.
        bad |= local & ~represented & (H<max(minima))
    return bad

@lru_cache(maxsize=7)
def sector_geometry(sector: str) -> dict:
    """Budget geometry for one sector, without shallow cells, with its source checksum."""
    label,lon,lat,H,area,dx,dy=geometry();m=label==int(sector[1:])
    return dict(**budget_geometry(H[m],area[m],shallow_mask(sector)[m]),
        source_sha256=sha256(ROOT/'data/spatial/sector_labels.npz'))

def support_cells(sector: str) -> list[dict]:
    """Model cells feeding a sector, with overlap-area weights (S2 borrows its nearest wet cell)."""
    support = read('data/spatial/forcing_support.json')['sectors'][sector]
    if sector=='S2':
        return [dict(support['nearest_wet_cell_if_poorly_supported'],weight=1.)]
    cells = support['wet_cells']
    total = sum(c['overlap_km2'] for c in cells)
    return [dict(c,weight=c['overlap_km2']/total) for c in cells]

def spatial_preflight(sectors: tuple = SECTORS) -> dict:
    """Check every local DTM cell; collect failures rather than skip shallow water."""
    label,lon,lat,H,area,dx,dy = geometry()
    reports = {}; errors = []
    static_path = ROOT/'data/raw/copernicus/cmems_mod_med_phy_my_4.2km_static_gulf.nc'
    with xr.open_dataset(static_path) as ds:
        z = ds.depth.values; mask = ds['mask'].values.astype(bool)
        for sector in sectors:
            local = label==int(sector[1:]); failed = np.zeros_like(local)
            represented = np.zeros_like(local)
            for cell in support_cells(sector):
                i = coordinate_index(ds.longitude.values,cell['lon']); j = coordinate_index(ds.latitude.values,cell['lat'])
                if sector=='S2':
                    overlap = local
                else:
                    hx = abs(np.diff(ds.longitude.values.astype(float)).mean())/2
                    hy = abs(np.diff(ds.latitude.values.astype(float)).mean())/2
                    # Positive rectangular intersections, including split DTM boundary cells.
                    overlap = local & (np.abs(lon[None,:]-cell['lon'])<hx+dx/2) & (np.abs(lat[:,None]-cell['lat'])<hy+dy/2)
                wet = z[mask[:,j,i]]
                if not len(wet):
                    errors.append(dict(sector=sector,reason='designated support cell has no wet levels'))
                    continue
                failed |= overlap & (H<float(wet.min()))
                represented |= overlap
            # Unsupported area borrows supported mean. It still must have admissible local levels.
            minimum = min(min(c['wet_levels_m']) for c in support_cells(sector))
            failed |= local & ~represented & (H<minimum)
            try:g = sector_geometry(sector)
            except ValueError as exc:
                errors.append(dict(sector=sector,reason=str(exc)));continue
            failed=shallow_mask(sector)
            bad_area = float(area[failed].sum())
            reports[sector] = dict(**g,borrowed=sector=='S2',support_cells=support_cells(sector),
                no_admissible_level_cells=int(failed.sum()),no_admissible_level_area_m2=bad_area,
                no_admissible_level_area_fraction=g['a_sh'],
                shallowest_depth_m=float(H[local].min()),first_wet_level_m=float(minimum),
                unsupported_area_fraction=float(area[local & ~represented].sum()/g['sector_area_m2']),
                status='passed')
    return dict(status='failed' if errors else 'passed',sectors=reports,errors=errors,
                assumption_ids=['A-FS1','A-FS2','A-DL1','A-EXP1','A-SHALLOW1'],
                static_sha256=sha256(static_path))

@dataclass(frozen=True)
class Overrides:
    """Validated multiplicative forcing overrides (bias corrections) applied when loading a sector."""
    temperature_offset: float = 0.
    ventilation_multiplier: float = 1.
    om_multiplier: float = 1.
    def __post_init__(self):
        """Reject non-finite offsets and negative multipliers."""
        if not all(np.isfinite(v) for v in (self.temperature_offset,self.ventilation_multiplier,self.om_multiplier)) or self.ventilation_multiplier<0 or self.om_multiplier<0:
            raise ValueError('finite overrides; nonnegative multipliers required')

@dataclass
class SectorForcing:
    """Hourly forcing for one sector; identical for every member of a run."""
    # Hourly mapped local saturation, T/S and upper saturation; independent of members.
    Tb: np.ndarray
    Sb: np.ndarray
    Ts: np.ndarray
    Ss: np.ndarray
    sat_bottom: np.ndarray
    above: np.ndarray
    wind: np.ndarray
    h_eff: float
    volume: float
    area: float
    provenance: dict
    spinup: object = None
    def validate(self, days: int = 122) -> None:
        """Require complete finite hourly support and in-bounds geometry/state variables."""
        for name in ('Tb','Sb','Ts','Ss','sat_bottom','above','wind'):
            a = np.asarray(getattr(self,name))
            if a.shape!=(days*24,) or not np.isfinite(a).all():
                raise ValueError(f'{name}: complete finite UTC hourly support required')
        if min(self.h_eff,self.volume,self.area)<=0:
            raise ValueError('positive geometry required')
        if any(np.any((getattr(self,n)<lo)|(getattr(self,n)>hi)) for n,lo,hi in
               [('Tb',5,30),('Ts',5,30),('Sb',20,40),('Ss',20,40)]):
            raise ValueError('A-RHO1 applicability bounds exceeded')


def _profiles(kind,variable,sector,case):
    """Read coordinate-matched profiles; event daily bins, B0 equal-year months."""
    suffix='mon' if case=='B0' else 'evt'
    paths=list((ROOT/'data/raw/copernicus').glob(f'phy_{kind}_{suffix}_*.nc'))
    if len(paths)!=1: raise ValueError(f'expected one {kind}/{suffix} file')
    path=paths[0]
    with xr.open_dataset(path) as ds:
        units=ds[variable].attrs.get('units')
        if units!=('degrees_C' if kind=='temp' else '0.001'):
            raise ValueError(f'inconsistent {variable} units: {units}')
        times=pd.DatetimeIndex(ds.time.values)
        expected=pd.date_range('2015-01-01','2025-12-01',freq='MS') if case=='B0' else DATES
        if not times.equals(expected):raise ValueError(f'{path.name}: time gaps/alignment')
        profiles=[]
        for cell in support_cells(sector):
            i=coordinate_index(ds.longitude.values,cell['lon']);j=coordinate_index(ds.latitude.values,cell['lat'])
            v=ds[variable].isel(longitude=i,latitude=j).values.astype(float)
            if case=='B0':
                monthly=np.stack([v[times.month==month].mean(axis=0) for month in range(1,13)])
                anchors=pd.DatetimeIndex([f'2025-{m:02d}-15T12:00' for m in range(1,13)])
                # Cyclic anchors on a 365-day synthetic calendar; hourly profile interpolation first.
                a=(anchors-pd.Timestamp('2025-01-01')).total_seconds().to_numpy()/3600
                cyclic=np.concatenate([a-8760,a,a+8760])
                data=np.concatenate([monthly,monthly,monthly],axis=0)
                hour=np.mod(np.arange(8760)+212*24,8760)
                v=np.column_stack([np.interp(hour,cyclic,data[:,z]) for z in range(data.shape[1])])
            else:
                v=np.repeat(v,24,axis=0)
            profiles.append(v)
        return ds.depth.values.astype(float),profiles,{str(path.relative_to(ROOT)):sha256(path)}


def _map_local_uncached(sector,case,temperature_offset=0.):
    """Rectangular DTM/model intersections and finite local wet-level interpolation.

    This is deliberately separate from preflight: failed support never enters a run.
    Saturation is evaluated locally before layer-volume reduction.
    """
    depth,temp,hashes=_profiles('temp','thetao',sector,case)
    sal_depth,sal,sal_hashes=_profiles('sal','so',sector,case);hashes.update(sal_hashes)
    if not np.allclose(depth,sal_depth,rtol=0,atol=1e-5): raise ValueError('T/S level mismatch')
    label,lon,lat,H,area,dx,dy=geometry();local=(label==int(sector[1:])) & ~shallow_mask(sector);cells=support_cells(sector)
    dtm_y,dtm_x=np.where(local);h=H[local].astype(float);a=area[local]
    x=lon[dtm_x];y=lat[dtm_y]
    intersections=[]
    with xr.open_dataset(ROOT/'data/raw/copernicus/cmems_mod_med_phy_my_4.2km_static_gulf.nc') as ds:
        hx=abs(np.diff(ds.longitude.values.astype(float)).mean())/2
        hy=abs(np.diff(ds.latitude.values.astype(float)).mean())/2
        masks=[]
        for cell in cells:
            i=coordinate_index(ds.longitude.values,cell['lon']);j=coordinate_index(ds.latitude.values,cell['lat'])
            zi=[coordinate_index(ds.depth.values,z) for z in depth]
            masks.append(ds['mask'].values[zi,j,i].astype(bool))
            frac=np.ones_like(h) if sector=='S2' else (
                np.maximum(0,np.minimum(x+dx/2,cell['lon']+hx)-np.maximum(x-dx/2,cell['lon']-hx))/dx *
                np.maximum(0,np.minimum(y+dy/2,cell['lat']+hy)-np.maximum(y-dy/2,cell['lat']-hy))/dy)
            intersections.append(a*frac)
    # Dry/outside footprints borrow the supported mean profile, still mapped to local H.
    covered=np.sum(intersections,axis=0);missing=np.maximum(a-covered,0)
    weights=np.array([v.sum() for v in intersections]);weights/=weights.sum()
    if np.any(missing>1e-6):
        temp.append(sum(w*v for w,v in zip(weights,temp)))
        sal.append(sum(w*v for w,v in zip(weights,sal)))
        masks.append(np.logical_and.reduce(masks));intersections.append(missing)
    s=np.minimum(5,h/3);b=np.minimum(3,h/3)
    midpoints=(s/2,(s+h-b)/2,h-b/2);thickness=(s,h-b-s,b)
    hours=len(temp[0]);out={k:np.zeros(hours) for k in ('Tb','Sb','Ts','Ss','sat_bottom','above')}
    denominators=[float((a*t).sum()) for t in thickness]
    diag=[]
    for cell_index,(tprofiles,sprofiles,mask,patch) in enumerate(zip(temp,sal,masks,intersections)):
        ids=np.flatnonzero(patch>1e-6)
        if not len(ids):continue
        hh=h[ids];ww=patch[ids]
        for layer,(mid,thick) in enumerate(zip(midpoints,thickness)):
            ztarget=mid[ids];weight=ww*thick[ids]
            extrap_area=0.;excluded=0
            levels=set();maxoffset=0.
            valid=mask & np.all(np.isfinite(tprofiles),axis=0) & np.all(np.isfinite(sprofiles),axis=0)
            # Cached inputs are complete; reject variable missing support rather than hide it.
            if np.any(mask & ~valid):raise ValueError('nonfinite cached T/S wet-level support')
            z=depth[valid]
            if not len(z) or np.any(hh<z.min()):raise ValueError('no admissible finite local wet level')
            last=np.searchsorted(z,hh,side='right')-1
            lo=np.minimum(np.maximum(np.searchsorted(z,ztarget,side='right')-1,0),last)
            hi=np.minimum(np.searchsorted(z,ztarget),last)
            frac=np.divide(ztarget-z[lo],z[hi]-z[lo],out=np.zeros_like(hh),where=hi!=lo)
            frac=np.clip(frac,0,1)
            tv=tprofiles[:,valid];sv=sprofiles[:,valid]
            T=tv[:,lo]+frac*(tv[:,hi]-tv[:,lo])+temperature_offset
            S=sv[:,lo]+frac*(sv[:,hi]-sv[:,lo]);sat=saturation(T,S)
            for name,val in ((('Ts' if layer==0 else 'Tb' if layer==2 else None),T),
                             (('Ss' if layer==0 else 'Sb' if layer==2 else None),S),
                             (('sat_bottom' if layer==2 else 'above' if layer==1 else None),sat)):
                if name:out[name]+=np.sum(val*weight,axis=1)/denominators[layer]
            ext=(ztarget<z[0])|(ztarget>z[last])
            extrap_area=float(ww[ext].sum())
            maxoffset=float(np.maximum(z[0]-ztarget,ztarget-z[last]).max())
            levels.update(z[np.unique(np.concatenate([lo,hi]))].tolist())
            excluded=int(np.sum(z[None,:]>hh[:,None]))
            diag.append(dict(support_index=cell_index,layer=layer,bracketing_levels_m=sorted(levels),
                maximum_extrapolated_area_m2=extrap_area,maximum_offset_m=max(0,maxoffset),
                maximum_below_seabed_levels_excluded=excluded))
    geometry_info=sector_geometry(sector)
    shallow_context=[]
    if geometry_info['a_sh']>0:
        for i,(tp,sp,mask) in enumerate(zip(temp,sal,masks)):
            first=np.flatnonzero(mask)[0]
            shallow_context.append(dict(support_index=i,first_wet_level_m=float(depth[first]),
                T_C_range=[float(tp[:,first].min()+temperature_offset),float(tp[:,first].max()+temperature_offset)],
                S_range=[float(sp[:,first].min()),float(sp[:,first].max())],
                O2_saturation_mL_L_range=[float(saturation(tp[:,first]+temperature_offset,sp[:,first]).min()),
                                        float(saturation(tp[:,first]+temperature_offset,sp[:,first]).max())],
                label='MODELLED context; SYNTHETIC shallow-mixed normoxia; extrapolated; excluded from every budget weight'))
    return out,dict(shallow_context=shallow_context,source_hashes=hashes,spatial_diagnostics=diag,**geometry_info,
        labels=['MODELLED','SYNTHETIC'],assumption_ids=['A-FS1','A-FS2','A-DL1','A-O2S1','A-SAT1','A-SHALLOW1'],
        solubility_version=SOLUBILITY_VERSION,primary_solubility_source_verified_locally=False)


@lru_cache(maxsize=1)
def forcing_cache_contract() -> dict[str, str]:
    """Checksums of every input that can change the mapped forcing, used as the cache key."""
    paths=list((ROOT/'data/raw/copernicus').glob('*.nc'))+[ROOT/'data/spatial/sector_labels.npz',ROOT/'data/spatial/forcing_support.json',Path(__file__)]
    return {str(p):sha256(p) for p in paths}

def _map_local(sector,case,temperature_offset=0.):
    import hashlib,os
    key=hashlib.sha256(json.dumps([sector,case,temperature_offset,forcing_cache_contract()],sort_keys=True).encode()).hexdigest()
    directory=Path(os.environ.get('SENTINEL_TASK22_ROOT',str(Path.home()/'sentinel_runs/task22-20261213T055820Z')))/'forcing-cache';directory.mkdir(parents=True,exist_ok=True)
    path=directory/(key+'.npz')
    if path.exists():
        with np.load(path,allow_pickle=False) as z:
            return {k:z[k].copy() for k in ('Tb','Sb','Ts','Ss','sat_bottom','above')},json.loads(str(z['provenance']))
    values,provenance=_map_local_uncached(sector,case,temperature_offset)
    tmp=directory/(key+f'.{os.getpid()}.tmp')
    with tmp.open('wb') as stream:np.savez_compressed(stream,**values,provenance=json.dumps(provenance))
    tmp.replace(path)
    return values,provenance


def load_sector(sector: str, case: str, overrides: Overrides | None = None) -> SectorForcing:
    """Load one sector's forcing across the mandatory spatial gate, caching the mapped profiles.

    B0 carries the full eleven-year cyclic spin-up; the reporting segment is the same cycle phase.
    """
    if sector not in SECTORS or case not in ('B0','H-obs','H-OM'):
        raise ValueError('unknown sector/case')
    report=spatial_preflight([sector])
    if report['errors']:raise ForcingGateError(report)
    override=overrides or Overrides()
    try:
        values,provenance=_map_local(sector,case,override.temperature_offset)
        event,clim,bora=load_wind()
        provenance.update(bora_diagnostic=bora,om_multiplier=override.om_multiplier,
            ventilation_multiplier=override.ventilation_multiplier,spatial_preflight=report)
        g=sector_geometry(sector)
        kwargs=dict(h_eff=g['h_eff_m'],volume=g['bottom_volume_m3'],area=g['area_m2'],provenance=provenance)
        if case=='B0':
            spin=SectorForcing(**values,wind=clim,**kwargs);spin.validate(365)
            # Reporting segment starts at synthetic August 1, same cycle phase.
            f=SectorForcing(**{k:v[:2928] for k,v in values.items()},wind=clim[:2928],spinup=spin,**kwargs)
        else:f=SectorForcing(**values,wind=event.speed.to_numpy(),**kwargs)
        f.validate();return f
    except (ValueError,KeyError,OSError) as exc:
        raise ForcingGateError(dict(errors=[dict(sector=sector,reason=str(exc))])) from exc
