import { Outlet } from "react-router"
import { NebulaShell } from "@/components/atmosphere"

export default function AppLayout() {
    return (
        <NebulaShell stars="sides">
            <Outlet />
        </NebulaShell>
    )
}
