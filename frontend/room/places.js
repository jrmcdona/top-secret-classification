// Where each case happens: the city in the USA, and the place overseas when there is one.
export const CITY = { 1: [-95.99, 36.15], 2: [-122.33, 47.61], 3: [-80.19, 25.76], 4: [-71.06, 42.36], 5: [-84.39, 33.75], 6: [-96.79, 46.88], 7: [-112.07, 33.45], 8: [-90.07, 29.95], 9: [-80, 40.44], 10: [-95.94, 41.26], 11: [-122.42, 37.77], 12: [-86.78, 36.16], 13: [-104.99, 39.74], 14: [-87.63, 41.88], 15: [-116.2, 43.62], 16: [-115.14, 36.17], 17: [-95.37, 29.76], 18: [-108.5, 45.78], 19: [-106.49, 31.76], 20: [-81.66, 30.33] };
export const ABROAD = { 2: ["Tallinn", 24.75, 59.44], 8: ["Veracruz", -96.13, 19.18], 11: ["Shanghai", 121.47, 31.23], 20: ["Zurich", 8.54, 47.38] };

// Where the state police and the fusion center for each case sit. Without an entry, they are in the same city.
const STATE = { 1: ["Oklahoma City", -97.52, 35.47], 2: ["Olympia", -122.9, 47.04], 3: ["Tallahassee", -84.28, 30.44], 6: ["Bismarck", -100.78, 46.81], 8: ["Baton Rouge", -91.15, 30.45], 9: ["Harrisburg", -76.88, 40.27], 10: ["Lincoln", -96.7, 40.81], 11: ["Sacramento", -121.49, 38.58], 14: ["Springfield", -89.65, 39.8], 16: ["Carson City", -119.77, 39.16], 17: ["Austin", -97.74, 30.27], 18: ["Helena", -112.04, 46.59], 19: ["Austin", -97.74, 30.27], 20: ["Tallahassee", -84.28, 30.44] };
// Real ports of entry. The nearest one answers for the border.
const PORTS = [["Blaine", -122.75, 48.99], ["Sweetgrass", -111.96, 49], ["Pembina", -97.24, 48.97], ["Detroit", -83.05, 42.32], ["Buffalo", -78.9, 42.9], ["Boston", -71.06, 42.36], ["New York", -73.78, 40.64], ["Miami", -80.19, 25.76], ["New Orleans", -90.07, 29.95], ["Houston", -95.37, 29.76], ["Laredo", -99.51, 27.5], ["El Paso", -106.49, 31.76], ["San Ysidro", -117.03, 32.54], ["Los Angeles", -118.26, 33.74], ["San Francisco", -122.42, 37.77]];
const far = (a, b) => { const r = Math.PI / 180, s = Math.sin((b[1] - a[1]) * r / 2) ** 2 + Math.cos(a[1] * r) * Math.cos(b[1] * r) * Math.sin((b[0] - a[0]) * r / 2) ** 2; return 12742 * Math.asin(Math.sqrt(s)); };
/** The real place of an agency for this case: [town, longitude, latitude]. null means in the city itself. */
export function seat(agency, p, scene) {
  let s = null;
  if (agency === "interpol") s = ["Lyon", 4.84, 45.76];
  if (agency === "ally") s = ["London", -0.12, 51.49];
  if (agency === "border") s = PORTS.reduce((a, b) => far(scene, b.slice(1)) < far(scene, a.slice(1)) ? b : a);
  if ((agency === "state" || agency === "fusion") && !p.abroad) s = STATE[p.id] ?? null;
  if (agency === "marshals" && p.abroad) s = ["Washington", -77.04, 38.9];
  return s && far(scene, s.slice(1)) > 60 ? s : null;
}
