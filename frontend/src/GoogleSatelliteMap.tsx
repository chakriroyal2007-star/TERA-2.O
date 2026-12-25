import { useEffect, useRef, useState } from "react";

type Coordinate = [number, number];
type LatLng = { lat: number; lng: number };
type Listener = { remove: () => void };
type GoogleMap = {
  fitBounds: (bounds: object, padding: number) => void;
  setCenter: (center: LatLng) => void;
  setZoom: (zoom: number) => void;
  addListener: (event: string, fn: (event: { latLng?: { lat: () => number; lng: () => number } }) => void) => Listener;
};
type MapEvent = { latLng?: { lat: () => number; lng: () => number } };
type Overlay = { setMap: (map: GoogleMap | null) => void; addListener: (event: string, fn: (event: MapEvent) => void) => Listener };
type Maps = {
  Map: new (container: HTMLElement, options: object) => GoogleMap;
  Marker: new (options: object) => Overlay;
  Polyline: new (options: object) => Overlay;
  Circle: new (options: object) => Overlay;
  LatLngBounds: new () => { extend: (point: LatLng) => void };
  InfoWindow: new (options: object) => { open: (options: object) => void; close: () => void };
};

type GoogleWindow = Window & { google?: { maps?: Maps }; gm_authFailure?: () => void };
let loading: Promise<Maps> | undefined;
const authFailureListeners = new Set<() => void>();
let restoreAuthHandler: (() => void) | undefined;

function subscribeToAuthFailure(listener: () => void) {
  const browser = window as GoogleWindow;
  if (!authFailureListeners.size) {
    const previous = browser.gm_authFailure;
    const handler = () => {
      for (const notify of [...authFailureListeners]) notify();
      previous?.();
    };
    browser.gm_authFailure = handler;
    restoreAuthHandler = () => {
      if (browser.gm_authFailure === handler) browser.gm_authFailure = previous;
    };
  }
  authFailureListeners.add(listener);
  return () => {
    authFailureListeners.delete(listener);
    if (!authFailureListeners.size) {
      restoreAuthHandler?.();
      restoreAuthHandler = undefined;
    }
  };
}

function loadGoogleMaps(key: string): Promise<Maps> {
  const browser = window as GoogleWindow;
  if (browser.google?.maps?.Map) return Promise.resolve(browser.google.maps);
  if (!loading) {
    loading = new Promise<Maps>((resolve, reject) => {
      const script = document.createElement("script");
      const cleanup = () => {
        window.clearTimeout(timeout);
        script.onload = null;
        script.onerror = null;
      };
      const fail = () => {
        cleanup();
        script.remove();
        reject(new Error("Google Maps could not load"));
      };
      const timeout = window.setTimeout(fail, 8000);
      script.src = "https://maps.googleapis.com/maps/api/js?" + new URLSearchParams({ key, v: "weekly" });
      script.async = true;
      script.onload = () => {
        if (browser.google?.maps?.Map) {
          cleanup();
          resolve(browser.google.maps);
        } else {
          fail();
        }
      };
      script.onerror = fail;
      document.head.append(script);
    }).catch((error: unknown) => {
      loading = undefined;
      throw error;
    });
  }
  return loading;
}

export type GooglePin = { position: Coordinate; title: string; detail?: string; draggable?: boolean; onClick?: () => void };
export type GoogleRoute = { coordinates: Coordinate[]; color?: string; weight?: number; opacity?: number };

export function GoogleSatelliteMap({
  apiKey, center, focus, accuracyRadius, pins, routes, fitCoords, fitTrigger, onPick, onFailure,
}: {
  apiKey: string;
  center: Coordinate;
  focus?: Coordinate;
  accuracyRadius?: number;
  pins: GooglePin[];
  routes: GoogleRoute[];
  fitCoords: Coordinate[];
  fitTrigger: number;
  onPick?: (lat: number, lng: number) => void;
  onFailure: () => void;
}) {
  const host = useRef<HTMLDivElement>(null);
  const [loaded, setLoaded] = useState<{ api: Maps; map: GoogleMap }>();
  const latest = useRef({ center, fitCoords, onPick, onFailure });
  latest.current = { center, fitCoords, onPick, onFailure };
  const focusLat = focus?.[0];
  const focusLng = focus?.[1];
  const point = ([lat, lng]: Coordinate) => ({ lat, lng });

  useEffect(() => {
    let active = true;
    const unsubscribe = subscribeToAuthFailure(() => {
      if (active) latest.current.onFailure();
    });
    let click: Listener | undefined;
    loadGoogleMaps(apiKey).then((api) => {
      if (!active || !host.current) return;
      const map = new api.Map(host.current, {
        center: point(latest.current.center), zoom: latest.current.onPick ? 16 : 13, mapTypeId: "satellite",
        streetViewControl: false, fullscreenControl: false, mapTypeControl: true, clickableIcons: false,
      });
      click = map.addListener("click", ({ latLng }) => {
        if (latLng) latest.current.onPick?.(latLng.lat(), latLng.lng());
      });
      setLoaded({ api, map });
    }).catch(() => { if (active) latest.current.onFailure(); });
    return () => {
      active = false;
      click?.remove();
      unsubscribe();
    };
  }, [apiKey]);

  useEffect(() => {
    if (!loaded) return;
    const { api, map } = loaded;
    const coords = latest.current.fitCoords;
    if (coords.length > 1) {
      const bounds = new api.LatLngBounds();
      coords.forEach((coord) => bounds.extend(point(coord)));
      map.fitBounds(bounds, 40);
    } else if (coords.length === 1) {
      map.setCenter(point(coords[0]));
    }
  }, [loaded, fitTrigger]);

  useEffect(() => {
    if (loaded && focusLat != null && focusLng != null) {
      loaded.map.setCenter({ lat: focusLat, lng: focusLng });
    }
  }, [loaded, focusLat, focusLng]);

  useEffect(() => {
    if (!loaded || focusLat == null || focusLng == null || accuracyRadius === undefined) return;
    const circle = new loaded.api.Circle({
      map: loaded.map, center: { lat: focusLat, lng: focusLng }, radius: accuracyRadius,
      strokeColor: "#38bdf8", fillColor: "#38bdf8", fillOpacity: 0.16, clickable: false,
    });
    return () => circle.setMap(null);
  }, [loaded, focusLat, focusLng, accuracyRadius]);

  useEffect(() => {
    if (!loaded) return;
    const { api, map } = loaded;
    const markerWindows = pins.map((pin) => {
      const marker = new api.Marker({ map, position: point(pin.position), title: pin.title, draggable: pin.draggable ?? false });
      const label = document.createElement("div");
      label.textContent = [pin.title, pin.detail].filter(Boolean).join(" · ");
      const popup = new api.InfoWindow({ content: label });
      const click = marker.addListener("click", () => { pin.onClick?.(); popup.open({ map, anchor: marker }); });
      const drag = pin.draggable ? marker.addListener("dragend", ({ latLng }) => {
        if (latLng) latest.current.onPick?.(latLng.lat(), latLng.lng());
      }) : undefined;
      return { marker, popup, click, drag };
    });
    const lines = routes.filter((route) => route.coordinates.length > 1).map((route) => new api.Polyline({
      map, path: route.coordinates.map(point), strokeColor: route.color ?? "#0284c7",
      strokeWeight: route.weight ?? 5, strokeOpacity: route.opacity ?? 0.9,
    }));
    return () => {
      markerWindows.forEach(({ marker, popup, click, drag }) => { click.remove(); drag?.remove(); popup.close(); marker.setMap(null); });
      lines.forEach((line) => line.setMap(null));
    };
  }, [loaded, pins, routes]);

  return <div ref={host} className="map tera-google-map" aria-label="Google satellite map" />;
}
