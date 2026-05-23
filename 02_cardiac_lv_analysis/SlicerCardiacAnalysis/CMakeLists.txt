cmake_minimum_required(VERSION 3.16.3...3.19.7 FATAL_ERROR)

project(CardiacAnalysis)

#-----------------------------------------------------------------------------
# Extension meta-information
set(EXTENSION_HOMEPAGE "https://github.com/FaizMedicalImaging/medical-imaging-portfolio")
set(EXTENSION_CATEGORY "Cardiac")
set(EXTENSION_CONTRIBUTORS "Faiz (Mayo Clinic, Scottsdale AZ)")
set(EXTENSION_DESCRIPTION
  "Automated segmentation of LV endocardium, LV myocardium, and RV endocardium
   from short-axis cine cardiac MRI. Computes EDV, ESV, ejection fraction,
   and LV myocardial mass with a native Qt panel in 3D Slicer.")
set(EXTENSION_ICONURL
  "https://raw.githubusercontent.com/FaizMedicalImaging/medical-imaging-portfolio/main/02_cardiac_lv_analysis/SlicerCardiacAnalysis/Resources/Icons/CardiacAnalysis.png")
set(EXTENSION_SCREENSHOTURLS "")
set(EXTENSION_DEPENDS "NA")

#-----------------------------------------------------------------------------
# Framework setup
find_package(Slicer REQUIRED)
include(${Slicer_USE_FILE})

#-----------------------------------------------------------------------------
# Extension modules
add_subdirectory(CardiacAnalysis)

#-----------------------------------------------------------------------------
include(${Slicer_EXTENSION_GENERATE_CONFIG})
include(${Slicer_EXTENSION_CPACK})
