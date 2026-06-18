// Tree-shaken ECharts build: register only what the day/zoom views actually use,
// instead of importing the full `echarts` bundle (~1.3 MB). Series: line + custom
// (event bars and full-height stress bands are custom series). Components: Grid
// (provides the cartesian x/y axes), Tooltip, AxisPointer (the linked crosshair).
// Canvas renderer. Adding a new chart feature means registering its module here.
import * as echarts from 'echarts/core'
import { CustomChart, LineChart } from 'echarts/charts'
import { AxisPointerComponent, GridComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'

echarts.use([
  LineChart,
  CustomChart,
  GridComponent,
  TooltipComponent,
  AxisPointerComponent,
  CanvasRenderer,
])

export default echarts
