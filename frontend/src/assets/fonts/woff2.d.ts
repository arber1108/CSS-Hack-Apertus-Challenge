/** Font files are inlined as data URLs by the build (angular.json, loader). */
declare module '*.woff2' {
  const url: string;
  export default url;
}
