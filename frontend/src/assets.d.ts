// Lets TypeScript accept image imports such as `import url from "./club-face.png"`.
declare module "*.png" {
  const src: string;
  export default src;
}
